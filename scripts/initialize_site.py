"""输出标准问答或按精确清单创建中性网站工程，默认零写入且永不覆盖。"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys

from harness_files import COMMON_FILES, SOURCE_ONLY_FILES, ensure_plain_path
from validate_harness import validate
from analytics_config import initial_analytics
from site_profile import initial_profile, normalize_profile


def json_bytes(value: object) -> bytes:
    """以固定 UTF-8 格式生成可读 JSON，不把数据插入命令或脚本。"""
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def initialization_questionnaire(source: Path) -> str:
    """从唯一标准块读取首轮提问，缺失或重复时失败而不猜测内容。"""
    path = source / "templates/initialization-form.md"
    ensure_plain_path(path.absolute())
    content = path.read_text(encoding="utf-8")
    marker = "<!-- harness-initialization-questionnaire:v1 -->"
    blocks = re.findall(re.escape(marker) + r"\s*\x60{3}text\n(.*?)\n\x60{3}", content, re.DOTALL)
    if content.count(marker) != 1 or len(blocks) != 1 or not blocks[0].strip():
        raise ValueError("initialization form must contain one nonempty questionnaire block")
    return blocks[0].strip()


def check_target(source: Path, target: Path) -> Path:
    """允许普通已有目录，保持源隔离并拒绝链接及嵌套 Harness 项目。"""
    if not target.is_absolute():
        raise ValueError("target must be an absolute path")
    ensure_plain_path(target)
    target = target.resolve()
    if target.exists() and not target.is_dir():
        raise ValueError("target must be a directory, not an existing file")
    if target.is_relative_to(source.resolve()) or source.resolve().is_relative_to(target):
        raise ValueError("target must be outside and must not contain the source Harness")
    if not target.parent.is_dir():
        raise ValueError("target parent must already exist")
    for parent in target.parents:
        if (parent / "harness.json").exists():
            raise ValueError("target must be outside another Harness project")
    return target


def inspect_target(target: Path, files: dict[str, bytes], allow_nonempty: bool) -> dict:
    """只列文件名并检查完整写入清单，已有内容既不读取也不覆盖。"""
    entries = sorted(item.name for item in target.iterdir()) if target.exists() else []
    state = "nonempty" if entries else ("empty" if target.exists() else "new")
    conflicts = set()
    for relative in files:
        path = target / relative
        ensure_plain_path(path)
        if path.exists():
            conflicts.add(relative)
        for parent in path.parents:
            if parent == target:
                break
            if parent.exists() and not parent.is_dir():
                conflicts.add(parent.relative_to(target).as_posix())
    # 下游禁止残留源专用入口；提前报告，避免复制完才自检失败。
    for relative in SOURCE_ONLY_FILES:
        path = target / relative
        if path.exists() or path.is_symlink():
            conflicts.add(relative)
    requires_confirmation = state == "nonempty" and not allow_nonempty
    return {
        "targetState": state, "existingEntries": entries,
        "requiresConfirmation": requires_confirmation,
        "conflicts": sorted(conflicts),
        "canApply": not requires_confirmation and not conflicts,
    }


def require_writable_target(inspection: dict) -> None:
    """使用非空目录的确认只授权新增文件，不能覆盖或消除冲突。"""
    if inspection["requiresConfirmation"]:
        raise ValueError("nonempty target requires explicit user confirmation; use --allow-nonempty only after confirmation")
    if inspection["conflicts"]:
        raise ValueError("target has conflicting paths; no files written and no overwrite allowed: "
                         + ", ".join(inspection["conflicts"]))


def plan_files(source: Path, name: str, slug: str, profile: dict | None, *, bifang_member: bool = False) -> dict[str, bytes]:
    """先完整验证源并在内存构造文件，使坏源在首次写入前失败。"""
    if not name.strip() or len(name) > 120 or any(ord(char) < 32 for char in name):
        raise ValueError("name must be a nonempty single line of at most 120 characters")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug) or len(slug) > 64:
        raise ValueError("slug must use ASCII kebab-case and be at most 64 characters")
    profile = initial_profile() if profile is None else normalize_profile(profile)
    if profile["status"] != "draft":
        raise ValueError("initialization accepts draft choices only; configure the website in its own project")
    errors = validate(source)
    if errors:
        raise ValueError("invalid source Harness: " + "; ".join(errors))
    metadata = json.loads((source / "harness.json").read_text(encoding="utf-8"))
    if metadata["kind"] != "harness":
        raise ValueError("terminal website projects cannot initialize another project")
    files = {relative: (source / relative).read_bytes() for relative in COMMON_FILES}
    mapped_sources = {relative: relative for relative in COMMON_FILES}
    routing = "WEBSITE.md" if bifang_member else "AGENTS.md"
    for target, template in ((routing, "templates/project-agents.txt"),
                             ("README.md", "templates/project-readme.txt")):
        content = (source / template).read_text(encoding="utf-8")
        content = content.replace("{{ROUTING}}", routing)
        content = content.replace("{{OPEN_PROJECT}}", "在毕方门户成员的 site/ 目录中，" if bifang_member
                                  else "把本目录拖入 Codex，作为独立项目打开，")
        content = content.replace("{{PROJECT_POLICY}}", "Git 由外层 Harness 管理。网站版本来源为本站 package.json。"
                                  if bifang_member else "不管理 Git。")
        # 展示名称仅进入 Markdown 标题，转义语法字符以免生成链接或 HTML。
        escaped_name = re.sub(r"([\\`*_{}\[\]()#+.!<>|])", r"\\\1", name.strip())
        files[target] = content.replace("{{NAME}}", escaped_name).encode("utf-8")
        mapped_sources[target] = template
    entries = {}
    for relative, content in files.items():
        original = (source / mapped_sources[relative]).read_bytes()
        entries[relative] = {
            "sourcePath": mapped_sources[relative],
            "sourceSha256": hashlib.sha256(original).hexdigest(),
            "installedSha256": hashlib.sha256(content).hexdigest(),
        }
    files["harness.json"] = json_bytes({
        "schemaVersion": 1, "kind": "project", "name": name.strip(),
        "slug": slug, "initialized": True,
        **({"bifangMember": True} if bifang_member else {}),
    })
    files[".harness/site-profile.json"] = json_bytes(profile)
    files[".harness/analytics.json"] = json_bytes(initial_analytics())
    files[".harness/upstream-lock.json"] = json_bytes({
        "schemaVersion": 1, "sourceName": metadata["name"],
        "sourceVersion": metadata["version"],
        "createdAt": datetime.now(timezone.utc).isoformat(), "files": entries,
    })
    return files


def initialize(source: Path, target: Path, name: str, slug: str, apply: bool, *,
               profile: dict | None = None, allow_nonempty: bool = False, bifang_member: bool = False) -> dict:
    """空目录直接复用，非空目录确认后只新增文件；预览始终零写入。"""
    source = source.absolute()
    target = check_target(source, target)
    files = plan_files(source, name, slug, profile, bifang_member=bifang_member)
    check_target(source, target)
    inspection = inspect_target(target, files, allow_nonempty)
    if apply:
        require_writable_target(inspection)
        if not target.exists():
            target.mkdir()
        # 完成内存计划及目录准备后再检查，不能沿用早先预览的空目录结论。
        check_target(source, target)
        require_writable_target(inspect_target(target, files, allow_nonempty))
        try:
            for relative, content in files.items():
                path = target / relative
                ensure_plain_path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(content)
            errors = validate(target)
            if errors:
                raise ValueError("; ".join(errors))
        except (OSError, ValueError) as exc:
            raise ValueError(f"initialization incomplete at {target}; no automatic deletion: {exc}") from exc
    return {
        "status": "created" if apply else "preview", "target": str(target),
        "fileCount": len(files), "files": sorted(files),
        "websiteRuntime": "not-created",
        **inspection,
        "siteProfile": json.loads(files[".harness/site-profile.json"]),
        "analyticsConfig": json.loads(files[".harness/analytics.json"]),
    }


def main() -> int:
    """输出只读标准提问，或解析创建参数返回 JSON，不运行 Git、网络或部署。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questionnaire", action="store_true", help="print the standard questions without writing files")
    parser.add_argument("--target", type=Path)
    parser.add_argument("--name")
    parser.add_argument("--slug")
    parser.add_argument("--profile", type=Path, help="optional draft JSON containing choices already provided")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--bifang-member", action="store_true", help="use WEBSITE.md under a Bifang member")
    parser.add_argument("--allow-nonempty", action="store_true",
                        help="use an existing nonempty directory after user confirmation; never overwrite files")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    try:
        creation_requested = args.apply or args.allow_nonempty or args.bifang_member or any(value is not None for value in
                                              (args.target, args.name, args.slug, args.profile))
        if args.questionnaire or not sys.argv[1:]:
            if creation_requested:
                parser.error("--questionnaire cannot be combined with creation arguments")
            print(initialization_questionnaire(source))
            return 0
        missing = [flag for flag, value in (("--target", args.target), ("--name", args.name),
                                            ("--slug", args.slug)) if value is None]
        if missing:
            parser.error("creation requires " + ", ".join(missing) + "; use --questionnaire to ask first")
        profile = None
        if args.profile is not None:
            ensure_plain_path(args.profile.absolute())
            profile = json.loads(args.profile.read_text(encoding="utf-8-sig"))
        result = initialize(source, args.target, args.name, args.slug, args.apply,
                            profile=profile, allow_nonempty=args.allow_nonempty, bifang_member=args.bifang_member)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
