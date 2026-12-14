"""在已配置下游站点中预览或安装受管分析加载器。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from urllib.parse import quote

from analytics_config import normalize_analytics
from analytics_runtime import render_runtime
from harness_files import ensure_plain_path
from site_profile import normalize_profile
from validate_harness import validate


START_MARKER = b"<!-- harness:analytics:start -->"
END_MARKER = b"<!-- harness:analytics:end -->"
MANIFEST = ".harness/analytics-integration.json"
STATIC_SCAN_EXCLUDES = {
    ".agents", ".codex", ".git", ".harness", ".venv", "dist", "docs", "examples",
    "node_modules", "playwright-report", "public", "release", "scripts", "templates",
    "test-results", "tests",
}
NESTED_SCAN_EXCLUDES = {".agents", ".codex", ".git", ".harness", ".venv", "node_modules"}


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    """拒绝重复 JSON 字段，避免后一个字段静默改变受管事实。"""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _entry_path(root: Path, raw: str, method: str, *,
                allow_missing: bool = False) -> tuple[str, Path]:
    """把用户明确给出的 HTML 入口限定在项目及所选方法的范围内。"""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("each entry must be a nonempty project-relative path")
    candidate = Path(raw)
    if candidate.is_absolute():
        raise ValueError("entry must be project-relative")
    target = root / candidate
    ensure_plain_path(target)
    resolved = target.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("entry escapes the project root")
    if (resolved.suffix.lower() != ".html"
            or (not resolved.is_file() and (not allow_missing or resolved.exists()))):
        raise ValueError("entry must be an existing regular HTML file")
    relative = resolved.relative_to(root).as_posix()
    parts = PurePosixPath(relative).parts
    if relative.startswith(".harness/"):
        raise ValueError("entry cannot be inside .harness")
    if method == "plain-static" and (parts[0].lower() in STATIC_SCAN_EXCLUDES
            or any(part.lower() in NESTED_SCAN_EXCLUDES for part in parts[:-1])):
        raise ValueError("static entry must be a public source HTML page, outside engineering/output directories")
    if method == "hugo" and not PurePosixPath(relative).is_relative_to(PurePosixPath("layouts")):
        raise ValueError("Hugo entries must be shared HTML templates under layouts/")
    return relative, resolved


def _script_reference(entry: str, method: str) -> str:
    if method == "hugo":
        return '{{ "harness/analytics.js" | relURL }}'
    depth = len(PurePosixPath(entry).parent.parts)
    relative = "../" * depth + "assets/harness/analytics.js"
    return quote(relative, safe="/.-_~")


def _marker_block(entry: str, method: str, newline: bytes) -> bytes:
    reference = _script_reference(entry, method).encode("ascii")
    return (START_MARKER + newline
            + b'<script defer src="' + reference + b'"></script>' + newline
            + END_MARKER)


def _marker_has_executable_context(original: bytes, start: int) -> bool:
    """拒绝位于外层注释或 HTML 非执行容器中的伪接入标记。"""
    before = original[:start]
    if before.rfind(b"<!--") > before.rfind(b"-->"):
        return False
    depths = {tag: 0 for tag in (b"template", b"noscript", b"script", b"style", b"textarea", b"title")}
    for match in re.finditer(
            br"</?(template|noscript|script|style|textarea|title)\b[^>]*>",
            before, flags=re.IGNORECASE):
        tag = match.group(1).lower()
        if match.group(0).lstrip().startswith(b"</"):
            depths[tag] = max(0, depths[tag] - 1)
        elif not match.group(0).rstrip().endswith(b"/>"):
            depths[tag] += 1
    return not any(depths.values())


def _source_html_files(root: Path, method: str) -> dict[str, Path]:
    """列举实际源码 HTML；排除工程/产物根，保留任意深度的公开页面。"""
    base = root / "layouts" if method == "hugo" else root
    ensure_plain_path(base)
    if not base.exists():
        return {}
    found: dict[str, Path] = {}
    for directory, directories, filenames in os.walk(base, followlinks=False):
        parent = Path(directory)
        exclusions = (STATIC_SCAN_EXCLUDES if method == "plain-static" and parent == root
                      else NESTED_SCAN_EXCLUDES)
        directories[:] = sorted(name for name in directories if name.lower() not in exclusions)
        for name in directories:
            ensure_plain_path(parent / name)
        for name in sorted(filenames):
            if Path(name).suffix.lower() != ".html":
                continue
            path = parent / name
            ensure_plain_path(path)
            if path.is_file():
                found[path.relative_to(root).as_posix()] = path
    return found


def _marker_entries(root: Path, method: str) -> set[str]:
    """查找受限源码范围内的标记，包含未登记复制页中的孤儿标记。"""
    return {relative for relative, path in _source_html_files(root, method).items()
            if START_MARKER in (content := path.read_bytes()) or END_MARKER in content}


def _copied_managed_block(original: bytes, owned_entries: set[str]) -> bool:
    """只认得曾受管路径生成的完整标准块；不接管新增或篡改的脚本。"""
    start = original.index(START_MARKER)
    end = original.index(END_MARKER) + len(END_MARKER)
    block = original[start:end]
    return any(block == _marker_block(entry, "plain-static", newline)
               for entry in owned_entries for newline in (b"\n", b"\r\n"))


def _update_entry(original: bytes, entry: str, method: str) -> bytes:
    """只插入或替换明确受管区；不重新编码 marker 外的 HTML。"""
    starts = [match.start() for match in re.finditer(re.escape(START_MARKER), original)]
    ends = [match.start() for match in re.finditer(re.escape(END_MARKER), original)]
    head_starts = list(re.finditer(br"<head(?:\s[^>]*)?>", original, flags=re.IGNORECASE))
    head_ends = list(re.finditer(br"</head\s*>", original, flags=re.IGNORECASE))
    if (len(head_starts) != 1 or len(head_ends) != 1
            or head_starts[0].end() > head_ends[0].start()):
        raise ValueError(f"entry must contain exactly one well-formed head element: {entry}")
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    block = _marker_block(entry, method, newline)
    if starts or ends:
        marker_end = ends[0] + len(END_MARKER) if len(ends) == 1 else -1
        if (len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]
                or starts[0] < head_starts[0].end() or marker_end > head_ends[0].start()):
            raise ValueError(f"analytics marker conflict in {entry}")
        if not _marker_has_executable_context(original, starts[0]):
            raise ValueError(f"analytics marker is inside a non-executable context in {entry}")
        return original[:starts[0]] + block + original[marker_end:]
    position = head_ends[0].start()
    prefix = b"" if position == 0 or original[:position].endswith((b"\n", b"\r")) else newline
    suffix = newline
    return original[:position] + prefix + block + suffix + original[position:]


def _read_manifest(path: Path, analytics_sha256: str) -> tuple[str, dict | None]:
    ensure_plain_path(path)
    if not path.exists():
        return "not-installed", None
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return "invalid", None
    required = {"schemaVersion", "status", "analyticsSha256", "method", "entries",
                "managedScript", "markerVersion"}
    entries = value.get("entries") if isinstance(value, dict) else None
    method = value.get("method") if isinstance(value, dict) else None
    expected_script = ({"hugo": "static/harness/analytics.js",
                        "plain-static": "assets/harness/analytics.js"}.get(method))
    if (not isinstance(value, dict) or set(value) != required
            or type(value.get("schemaVersion")) is not int or value.get("schemaVersion") != 1
            or value.get("status") != "installed"
            or type(value.get("markerVersion")) is not int or value.get("markerVersion") != 1
            or not re.fullmatch(r"[a-f0-9]{64}", str(value.get("analyticsSha256")))
            or expected_script is None or value.get("managedScript") != expected_script
            or not isinstance(entries, list) or not entries
            or not all(isinstance(item, str) and item for item in entries)
            or entries != sorted(set(entries))):
        return "invalid", None
    return ("current" if value.get("analyticsSha256") == analytics_sha256 else "stale"), value


def inspect_integration(root: Path) -> dict:
    """只读核对清单、当前配置快照、受管脚本和每个入口 marker。"""
    try:
        ensure_plain_path(root.absolute())
        root = root.resolve()
        profile = normalize_profile(json.loads(
            (root / ".harness/site-profile.json").read_text(encoding="utf-8"),
            object_pairs_hook=_strict_object,
        ))
        if profile["status"] != "configured":
            raise ValueError("analytics integration requires a configured site profile")
        config_path = root / ".harness/analytics.json"
        ensure_plain_path(config_path)
        config_bytes = config_path.read_bytes()
        configuration = normalize_analytics(json.loads(
            config_bytes.decode("utf-8"), object_pairs_hook=_strict_object,
        ))
        analytics_sha256 = hashlib.sha256(config_bytes).hexdigest()
        manifest_path = root / MANIFEST
        status, manifest = _read_manifest(manifest_path, analytics_sha256)
        if manifest is None:
            return {"status": status, "errors": ([] if status == "not-installed" else [
                "analytics integration manifest is invalid",
            ])}
        errors: list[str] = []
        method = profile["method"]
        expected_script = ("static/harness/analytics.js" if method == "hugo"
                           else "assets/harness/analytics.js")
        if manifest["method"] != method:
            errors.append("manifest method differs from site profile")
        if manifest["managedScript"] != expected_script:
            errors.append("manifest managedScript differs from selected method")
        entries = manifest["entries"]
        if not entries or entries != sorted(set(entries)):
            errors.append("manifest entries must be a nonempty sorted unique list")
        if not errors:
            script_path = root / expected_script
            ensure_plain_path(script_path)
            if not script_path.is_file():
                errors.append("managed analytics script is missing")
            elif status == "current" and script_path.read_bytes() != render_runtime(configuration):
                errors.append("managed analytics script differs from current configuration")
        if not errors:
            marker_entries = _marker_entries(root, method)
            orphaned = sorted(marker_entries - set(entries))
            if orphaned:
                errors.append("analytics markers exist outside the manifest: " + ", ".join(orphaned))
            if method == "plain-static":
                uncovered = sorted(set(_source_html_files(root, method)) - set(entries))
                if uncovered:
                    errors.append("public HTML pages are missing from the integration manifest: "
                                  + ", ".join(uncovered))
        if not errors:
            resolved_entry_paths: list[Path] = []
            for raw in entries:
                try:
                    relative, path = _entry_path(root, raw, method)
                    if any(os.path.samefile(path, previous) for previous in resolved_entry_paths):
                        raise ValueError(f"manifest entries resolve to the same physical file: {relative}")
                    resolved_entry_paths.append(path)
                    original = path.read_bytes()
                    if _update_entry(original, relative, method) != original:
                        errors.append(f"analytics marker is not current in {relative}")
                except (OSError, ValueError) as exc:
                    errors.append(str(exc))
        if errors:
            status = "invalid"
        return {"status": status, "errors": errors, "method": method,
                "analyticsSha256": analytics_sha256, "entries": entries,
                "managedScript": expected_script}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return {"status": "invalid", "errors": [str(exc)]}


def _write_atomic_cas(target: Path, before: bytes | None, content: bytes) -> None:
    """在同目录准备文件，以原字节作 CAS 后原子替换或排他创建。"""
    ensure_plain_path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    ensure_plain_path(target.parent)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent, prefix="analytics-integration-",
                                         suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
        ensure_plain_path(target)
        if before is None:
            if target.exists():
                raise ValueError(f"target appeared during integration: {target}")
            try:
                os.link(temporary, target)
            except FileExistsError as exc:
                raise ValueError(f"target appeared during integration: {target}") from exc
        else:
            if not target.exists() or target.read_bytes() != before:
                raise ValueError(f"target changed during integration: {target}")
            os.replace(temporary, target)
            temporary = None
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def integrate(root: Path, entries: list[str], apply: bool) -> dict:
    """规划完整变更后安装本地加载器、入口 marker 与不含 ID 的状态清单。"""
    ensure_plain_path(root.absolute())
    root = root.resolve()
    errors = validate(root)
    if errors:
        raise ValueError("invalid project: " + "; ".join(errors))
    metadata = json.loads((root / "harness.json").read_text(encoding="utf-8"),
                          object_pairs_hook=_strict_object)
    if metadata.get("kind") != "project":
        raise ValueError("analytics integration is only available in a downstream project")
    profile_path = root / ".harness/site-profile.json"
    ensure_plain_path(profile_path)
    profile_bytes = profile_path.read_bytes()
    profile = normalize_profile(json.loads(
        profile_bytes.decode("utf-8"), object_pairs_hook=_strict_object,
    ))
    if profile["status"] != "configured":
        raise ValueError("analytics integration requires a configured site profile")
    method = profile["method"]
    if not entries:
        raise ValueError("at least one explicit --entry is required")
    resolved_entries = [_entry_path(root, raw, method) for raw in entries]
    names = [entry[0] for entry in resolved_entries]
    if len(names) != len(set(names)):
        raise ValueError("entries must not contain duplicates")
    for index, (_, path) in enumerate(resolved_entries):
        if any(os.path.samefile(path, previous[1]) for previous in resolved_entries[:index]):
            raise ValueError("entries must not resolve to the same physical file")
    resolved_entries = sorted(resolved_entries)
    names = [entry[0] for entry in resolved_entries]

    config_path = root / ".harness/analytics.json"
    ensure_plain_path(config_path)
    config_bytes = config_path.read_bytes()
    configuration = normalize_analytics(json.loads(
        config_bytes.decode("utf-8"), object_pairs_hook=_strict_object,
    ))
    analytics_sha256 = hashlib.sha256(config_bytes).hexdigest()
    managed_name = ("static/harness/analytics.js" if method == "hugo"
                    else "assets/harness/analytics.js")
    managed_path = root / managed_name
    manifest_path = root / MANIFEST
    ensure_plain_path(managed_path)
    ensure_plain_path(manifest_path)
    prior_status, prior_manifest = _read_manifest(manifest_path, analytics_sha256)
    if prior_status == "invalid":
        raise ValueError("existing analytics integration manifest is invalid; inspect it before replacement")
    removed_entries: list[str] = []
    if prior_manifest is not None:
        if prior_manifest["method"] != method or prior_manifest["managedScript"] != managed_name:
            raise ValueError("site method changed; remove the previous managed integration explicitly")
        missing_previous = sorted(set(prior_manifest["entries"]) - set(names))
        for raw in missing_previous:
            _, previous_path = _entry_path(root, raw, method, allow_missing=True)
            if method == "plain-static" and not previous_path.exists():
                removed_entries.append(raw)
            else:
                raise ValueError("entries must retain previously managed pages: " + raw)
    source_entries = set(_source_html_files(root, method))
    marker_entries = _marker_entries(root, method)
    owned_entries = set(prior_manifest["entries"]) if prior_manifest is not None else set()
    orphaned = sorted(marker_entries - owned_entries - set(names))
    if orphaned:
        raise ValueError("unowned analytics markers exist outside the integration manifest: "
                         + ", ".join(orphaned))
    if method == "plain-static":
        uncovered = sorted(source_entries - set(names))
        if uncovered:
            raise ValueError("explicit entries must cover all public HTML pages: " + ", ".join(uncovered))

    manifest = {"schemaVersion": 1, "status": "installed",
                "analyticsSha256": analytics_sha256, "method": method,
                "entries": names, "managedScript": managed_name, "markerVersion": 1}
    plan: list[tuple[str, Path, bytes | None, bytes]] = []
    runtime = render_runtime(configuration)
    managed_before = managed_path.read_bytes() if managed_path.exists() else None
    if prior_manifest is None and managed_before is not None and managed_before != runtime:
        raise ValueError("existing analytics script has no managed manifest; refusing overwrite")
    if runtime != managed_before:
        plan.append((managed_name, managed_path, managed_before, runtime))
    adopted_entries: list[str] = []
    for relative, target in resolved_entries:
        before = target.read_bytes()
        after = _update_entry(before, relative, method)
        if relative not in owned_entries and (START_MARKER in before or END_MARKER in before):
            if (method != "plain-static" or not owned_entries
                    or not _copied_managed_block(before, owned_entries)):
                raise ValueError(f"unowned analytics marker in {relative}; copied block is not an exact managed match")
            adopted_entries.append(relative)
        if after != before:
            plan.append((relative, target, before, after))
    manifest_content = _json_bytes(manifest)
    manifest_before = manifest_path.read_bytes() if manifest_path.exists() else None
    if manifest_content != manifest_before:
        plan.append((MANIFEST, manifest_path, manifest_before, manifest_content))

    if apply:
        def assert_inputs_current() -> None:
            ensure_plain_path(profile_path)
            ensure_plain_path(config_path)
            if (not profile_path.is_file() or profile_path.read_bytes() != profile_bytes
                    or not config_path.is_file() or config_path.read_bytes() != config_bytes):
                raise ValueError("site profile or analytics configuration changed during integration")
            if set(_source_html_files(root, method)) != source_entries:
                raise ValueError("source HTML inventory changed during integration")

        # 在首个写入前复读全部目标，缩小并发修改导致的部分更新窗口。
        assert_inputs_current()
        for relative, target, before, _ in plan:
            ensure_plain_path(target)
            current = target.read_bytes() if target.exists() else None
            if current != before:
                raise ValueError(f"target changed during planning: {relative}")
        order = {managed_name: 0, MANIFEST: 2}
        for _, target, before, content in sorted(plan, key=lambda item: order.get(item[0], 1)):
            assert_inputs_current()
            _write_atomic_cas(target, before, content)
        assert_inputs_current()
        inspection = inspect_integration(root)
        if inspection.get("status") != "current":
            detail = "; ".join(str(item) for item in inspection.get("errors", []))
            raise ValueError("analytics integration did not remain current after apply"
                             + (f": {detail}" if detail else ""))

    return {"status": "installed" if apply else "preview", "priorIntegration": prior_status,
            "analyticsSha256": analytics_sha256, "method": method, "entries": names,
            "managedScript": managed_name, "changes": [item[0] for item in plan],
            "adoptedCopiedEntries": adopted_entries, "removedEntries": removed_entries,
            "networkRequestsByCommand": False, "providerDelivery": "not-checked"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--entry", action="append", required=True,
                        help="project-relative shared Hugo template or static HTML; repeat as needed")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(integrate(args.project_root, args.entry, args.apply),
                         ensure_ascii=False, indent=2))
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
