"""只检查 Harness 文件、元数据与本地文档链接，不宣称验证真实网站。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from harness_files import SKILLS, SOURCE_ONLY_FILES, ensure_plain_path, required_files
from analytics_config import normalize_analytics
from site_profile import normalize_profile


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    """拒绝重复 JSON 字段，避免校验与实际读取对同一文件得出歧义结果。"""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _json(text: str) -> object:
    return json.loads(text, object_pairs_hook=_strict_object)


def validate(root: Path, *, replaceable_fact: str | None = None) -> list[str]:
    """返回确定性错误列表；角色未知、缺文件及断链均失败关闭。"""
    if replaceable_fact not in {None, ".harness/site-profile.json", ".harness/analytics.json"}:
        return ["unsupported replaceable project fact"]
    errors: list[str] = []
    try:
        ensure_plain_path(root.absolute())
        root = root.resolve()
        ensure_plain_path(root / "harness.json")
        metadata = _json((root / "harness.json").read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("harness.json must be an object")
        kind = metadata.get("kind")
        if (type(metadata.get("schemaVersion")) is not int or metadata.get("schemaVersion") != 1
                or not isinstance(kind, str) or kind not in {"harness", "project"}):
            raise ValueError("unsupported schemaVersion or kind")
        if not isinstance(metadata.get("name"), str) or not metadata["name"].strip():
            raise ValueError("name must be a nonempty string")
        if metadata.get("initialized") is not (kind == "project"):
            raise ValueError("initialized does not match kind")
        if kind == "harness" and not re.fullmatch(r"\d+\.\d+\.\d+", str(metadata.get("version"))):
            raise ValueError("source version must use three numeric components")
    except (OSError, ValueError) as exc:
        return [str(exc)]

    texts: dict[str, str] = {}
    routing = "WEBSITE.md" if kind == "project" and metadata.get("bifangMember") is True else "AGENTS.md"
    for relative in required_files(kind, routing):
        path = root / relative
        try:
            ensure_plain_path(path)
            if not path.is_file():
                if relative == replaceable_fact:
                    continue
                raise ValueError("missing regular file")
            content = path.read_text(encoding="utf-8")
            if "\x00" in content:
                raise ValueError("NUL in text")
            texts[relative] = content
            if path.suffix == ".json" and relative != replaceable_fact:
                _json(content)
        except (OSError, ValueError) as exc:
            errors.append(f"{relative}: {exc}")

    try:
        from site_quality import catalog
        catalog(root)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append(f"block quality catalog: {exc}")

    expected = set(SKILLS if kind == "harness" else SKILLS[1:])
    skill_root = root / ".agents/skills"
    actual = {p.parent.name for p in skill_root.glob("*/SKILL.md")}
    missing_skills = expected - actual
    extra_skills = actual - expected if kind == "harness" else set()
    if missing_skills or extra_skills:
        errors.append(f"skills mismatch: missing={sorted(missing_skills)}, extra={sorted(extra_skills)}")
    for name in expected:
        content = texts.get(f".agents/skills/{name}/SKILL.md", "")
        header = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|$)", content, re.S)
        if not header:
            errors.append(f"{name}: missing frontmatter")
            continue
        fields = dict(re.findall(r"^(name|description):\s*([^\r\n]+)$", header[1], re.M))
        if fields.get("name") != name or not fields.get("description", "").strip():
            errors.append(f"{name}: invalid name or description")
        if f".agents/skills/{name}/SKILL.md" not in texts.get(routing, ""):
            errors.append(f"{name}: absent from {routing} routing")

    for relative, content in texts.items():
        if not relative.endswith(".md"):
            continue
        without_code = re.sub(r"```.*?```", "", content, flags=re.S)
        for link in re.findall(r"\[[^\]\n]+\]\(([^)\n]+)\)", without_code):
            target = urlsplit(link)
            if target.scheme or not target.path:
                continue
            path = (root / relative).parent / unquote(target.path)
            resolved = path.resolve()
            if not resolved.is_relative_to(root) or not resolved.exists():
                errors.append(f"{relative}: broken or escaping local link: {link}")

    if kind == "project":
        if replaceable_fact != ".harness/site-profile.json":
            try:
                profile = _json(texts.get(".harness/site-profile.json", "{}"))
                if normalize_profile(profile) != profile:
                    raise ValueError("site profile must store the complete normalized configuration")
            except (ValueError, TypeError) as exc:
                errors.append(f".harness/site-profile.json: {exc}")
        if replaceable_fact != ".harness/analytics.json":
            try:
                analytics = _json(texts.get(".harness/analytics.json", "{}"))
                if normalize_analytics(analytics) != analytics:
                    raise ValueError("analytics configuration must store the complete normalized configuration")
            except (ValueError, TypeError) as exc:
                errors.append(f".harness/analytics.json: {exc}")
        for relative in SOURCE_ONLY_FILES:
            if (root / relative).exists():
                errors.append(f"project retained source-only file: {relative}")
        try:
            lock = _json(texts.get(".harness/upstream-lock.json", "{}"))
            if (not isinstance(lock, dict) or type(lock.get("schemaVersion")) is not int
                    or lock.get("schemaVersion") != 1):
                raise ValueError("invalid upstream lock schema")
            entries = lock.get("files")
            expected_paths = set(required_files("project", routing)) - {
                "harness.json", ".harness/upstream-lock.json", ".harness/site-profile.json",
                ".harness/analytics.json",
            }
            if not isinstance(entries, dict) or set(entries) != expected_paths:
                raise ValueError("upstream lock inventory differs from managed files")
            if not re.fullmatch(r"\d+\.\d+\.\d+", str(lock.get("sourceVersion"))):
                raise ValueError("invalid sourceVersion in upstream lock")
            for relative, entry in entries.items():
                if not isinstance(entry, dict):
                    raise ValueError(f"invalid lock entry: {relative}")
                source_path = {
                    routing: "templates/project-agents.txt",
                    "README.md": "templates/project-readme.txt",
                }.get(relative, relative)
                if entry.get("sourcePath") != source_path:
                    raise ValueError(f"unexpected sourcePath in lock: {relative}")
                for field in ("sourceSha256", "installedSha256"):
                    if not re.fullmatch(r"[a-f0-9]{64}", str(entry.get(field))):
                        raise ValueError(f"invalid {field}: {relative}")
        except (ValueError, TypeError) as exc:
            errors.append(str(exc))
    return errors


def main() -> int:
    """打印实际错误并以非零退出；成功只表示工程文件检查通过。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    errors = validate(args.root)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        return 1
    print("Harness files validated; website behavior and deployment were not tested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
