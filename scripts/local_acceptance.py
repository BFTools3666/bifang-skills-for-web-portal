"""核对独立本地验收报告、栏目输出与证据身份，不执行浏览器或授予上线资格。"""

from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import hashlib
import ipaddress
from pathlib import Path
import re
from urllib.parse import urlsplit

from audit_site import (
    HEX_64, _artifact_placeholder_errors, _candidate_inputs,
    _file_identity, _localized_output_paths, _project_path,
    _read_json, sha256_artifact, sha256_source,
)
from harness_files import ensure_plain_path
from site_quality import page_plan, content_gate

LOCAL_CHECKS = frozenset({
    "content", "page-coverage", "module-components", "visual-design", "navigation",
    "responsive", "accessibility", "seo", "system-outputs", "analytics", "performance", "build",
})
DEFERRED_CHECKS = frozenset({
    "production-delivery", "deployment", "analytics-provider-receipt", "external-integrations",
})
REPORT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def _object(value: object, fields: set[str], label: str) -> dict:
    """只接受显式字段，防止把外部候选清单误当成本地通过报告。"""
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError(f"{label} requires the exact supported fields")
    return value


def _text(value: object, label: str) -> str:
    """证据说明与命令不可为空，但文本存在不证明内容真实。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def _preview_origin(value: object) -> str:
    """仅允许 localhost 或回环 IP 的精确 HTTP(S) origin，不访问网络。"""
    _text(value, "previewOrigin")
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
        raise ValueError("previewOrigin must be an exact local HTTP(S) origin without path or credentials")
    host = parsed.hostname
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if not local or host != host.lower() or parsed.port == 0:
        raise ValueError("previewOrigin must use localhost or a loopback IP")
    canonical_host = f"[{host}]" if ":" in host else host
    expected = f"{parsed.scheme}://{canonical_host}" + (f":{parsed.port}" if parsed.port else "")
    if value != expected:
        raise ValueError("previewOrigin must use a canonical exact origin")
    return value


class _Anchors(HTMLParser):
    """只收集真实 HTML 元素锚点，脚本或注释中的相同字符串不算区块。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: Counter[str] = Counter()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        anchor = values.get("id") or (values.get("name") if tag == "a" else None)
        if anchor:
            self.anchors[anchor] += 1


def _pages(artifact: Path, value: object, families: dict, profile: dict) -> None:
    """每个已选栏目和语言必须映射到存在的页面或唯一锚点，允许同页多区块。"""
    if not isinstance(value, list) or not value:
        raise ValueError("local pages must be a nonempty list")
    selected = {key for key, mode in families["families"].items() if mode != "omit"}
    required = {(family, language) for family in selected for language in profile["languages"]}
    covered: set[tuple[str, str]] = set()
    targets: set[tuple[tuple[int, int], str | None]] = set()
    parsed_files: dict[str, _Anchors] = {}
    for entry in value:
        entry = _object(entry, {"familyId", "language", "path", "anchor"}, "local page")
        family, language, relative, anchor = (entry[key] for key in ("familyId", "language", "path", "anchor"))
        if not isinstance(family, str) or family not in selected:
            raise ValueError("local page family must be selected in structure.md")
        if not isinstance(language, str) or language not in profile["languages"]:
            raise ValueError("local page language must be configured")
        target = _project_path(artifact, relative)
        if not target.is_file() or target.suffix.lower() != ".html":
            raise ValueError("local page path must identify an actual artifact HTML file")
        if anchor is not None and (not isinstance(anchor, str) or not anchor or
                                   any(character.isspace() for character in anchor)):
            raise ValueError("local page anchor must be null or a nonempty HTML identifier")
        # 相同页面/区块不能重复用来证明不同栏目或不同语言；主首页可不带锚点。
        identity = (_file_identity(target), anchor)
        if identity in targets:
            raise ValueError("local page targets must be distinct; use actual section anchors for shared pages")
        targets.add(identity)
        if relative not in parsed_files:
            document = target.read_text(encoding="utf-8-sig")
            if not document.strip():
                raise ValueError(f"local page is empty: {relative}")
            parser = _Anchors()
            parser.feed(document)
            parsed_files[relative] = parser
        if anchor is not None and parsed_files[relative].anchors[anchor] != 1:
            raise ValueError(f"local page anchor must exist exactly once: {relative}#{anchor}")
        covered.add((family, language))
    if required - covered:
        missing = ", ".join(f"{family}:{language}" for family, language in sorted(required - covered))
        raise ValueError("local page coverage is incomplete: " + missing)


def _block_coverage(artifact: Path, value: object, plan: dict, profile: dict) -> None:
    """绑定所有计划区块与语言；详情区块可映射到详情页，不能全指同一标题。"""
    required = {(family, block["id"], language)
                for family, spec in plan["families"].items() for block in spec["blocks"]
                for language in profile["languages"]}
    if not isinstance(value, list):
        raise ValueError("blockCoverage must be a list")
    seen, targets = set(), set()
    for entry in value:
        _object(entry, {"familyId", "blockId", "language", "path", "anchor"}, "block coverage")
        key = (entry["familyId"], entry["blockId"], entry["language"])
        if key not in required or key in seen:
            raise ValueError("unknown or duplicate block coverage")
        seen.add(key)
        path = _project_path(artifact, entry["path"])
        if not path.is_file() or path.suffix.lower() != ".html":
            raise ValueError("block coverage requires an HTML file")
        anchor = entry["anchor"]
        if not isinstance(anchor, str) or not anchor or any(c.isspace() for c in anchor):
            raise ValueError("block coverage requires a nonempty anchor")
        parser = _Anchors()
        parser.feed(path.read_text(encoding="utf-8-sig"))
        if parser.anchors[anchor] != 1:
            raise ValueError("block coverage anchor must exist exactly once")
        target = (_file_identity(path), anchor)
        if target in targets:
            raise ValueError("different blocks must have distinct targets")
        targets.add(target)
    if seen != required:
        raise ValueError("block coverage is incomplete")


def _system_outputs(artifact: Path, profile: dict, decisions: dict) -> None:
    """复用已确定路径的三项系统输出事实，其他自定义输出由独立证据覆盖。"""
    files = {item.relative_to(artifact).as_posix() for item in artifact.rglob("*") if item.is_file()}
    observed = {
        "notFound": not files.isdisjoint(_localized_output_paths(profile, "404.html")),
        "sitemap": not files.isdisjoint(_localized_output_paths(profile, "sitemap.xml")),
        "robots": "robots.txt" in files,
    }
    for key, present in observed.items():
        if present != (decisions["outputs"][key] == "adopt"):
            raise ValueError(f"local system output {key} does not match structure.md")


def _checks(report: Path, value: object, profile: dict) -> list[tuple[Path, tuple[int, int], str]]:
    """本地必检全部通过，逐项绑定独立证据，不能用 deferred 掩盖失败。"""
    if not isinstance(value, list):
        raise ValueError("local checks must be a list")
    required = set(LOCAL_CHECKS)
    if profile["multilingual"]:
        required.add("multilingual")
    seen: set[str] = set()
    identities = {_file_identity(report)}
    snapshots: list[tuple[Path, tuple[int, int], str]] = []
    for check in value:
        check = _object(check, {"id", "status", "environment", "observation", "evidence"}, "local check")
        key = check["id"]
        if not isinstance(key, str) or key not in required or key in seen:
            raise ValueError("local check IDs must be unique and belong to the required local checks")
        seen.add(key)
        if check["status"] != "passed":
            raise ValueError(f"required local check must be passed: {key}")
        _text(check["environment"], "local check environment")
        _text(check["observation"], "local check observation")
        evidence = check["evidence"]
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"local check requires nonempty evidence: {key}")
        for entry in evidence:
            entry = _object(entry, {"path", "sha256"}, "local evidence")
            path = _project_path(report.parent, entry["path"])
            if not path.is_file():
                raise ValueError("local evidence must be a regular file")
            identity = _file_identity(path)
            if identity in identities:
                raise ValueError("local evidence must be unique and separate from the report")
            identities.add(identity)
            content = path.read_bytes()
            if not content:
                raise ValueError("local evidence must be nonempty")
            expected = entry["sha256"]
            digest = hashlib.sha256(content).hexdigest()
            if not isinstance(expected, str) or not HEX_64.fullmatch(expected) or digest != expected:
                raise ValueError("local evidence sha256 does not match current bytes")
            snapshots.append((path, identity, digest))
    if required != seen:
        raise ValueError("local report lacks required checks: " + ", ".join(sorted(required - seen)))
    return snapshots


def _deferred(value: object) -> None:
    """后置外部验证逐项明确，不能把本地失败重新分类后取得通过。"""
    if not isinstance(value, list):
        raise ValueError("local deferred must be a list")
    seen: set[str] = set()
    for item in value:
        item = _object(item, {"id", "reason"}, "local deferred item")
        key = item["id"]
        if not isinstance(key, str) or key not in DEFERRED_CHECKS or key in seen:
            raise ValueError("only external validation may be deferred, with unique supported IDs")
        seen.add(key)
        reason = _text(item["reason"], f"local deferred reason for {key}")
        if reason.strip() == "说明本项为何后置或不适用，不表示通过。":
            raise ValueError(f"replace template deferred reason for {key} with the actual reason")
    if seen != DEFERRED_CHECKS:
        raise ValueError("local report must explicitly defer every external validation category")


def local_errors(root: Path, profile: dict, runtime: dict, system_outputs: dict,
                 content_readiness: dict, families: dict,
                 report_path: Path | None) -> tuple[list[str], str | None]:
    """只读核对本地证据；正式 origin 可未知，本地通过从不形成候选资格。"""
    relative: str | None = None
    try:
        if report_path is None:
            raise ValueError("local stage requires explicit --candidate release/<report-id>/manifest.json")
        report_path = report_path if report_path.is_absolute() else root / report_path
        ensure_plain_path(report_path)
        report_path = report_path.resolve()
        if report_path.parent.parent != root / "release" or report_path.name != "manifest.json":
            raise ValueError("local report must use release/<report-id>/manifest.json")
        relative = report_path.relative_to(root).as_posix()
        identity, raw = _file_identity(report_path), report_path.read_bytes()
        report = _read_json(report_path)
        schema = report.get("schemaVersion") if isinstance(report, dict) else None
        if type(schema) is not int or schema != 3:
            raise ValueError("local report requires schemaVersion 3 with actual block review; "
                             "use block_review.py --draft, not the candidate or audit output schema")
        _object(report, {"schemaVersion", "kind", "reportId", "status", "source", "inputs", "build",
                         "artifact", "previewOrigin", "pages", "checks", "deferred", "remainingRisks", "note",
                         "contentMode", "blockCoverage"}, "local report")
        if report["kind"] != "local-acceptance" or report["status"] != "passed":
            raise ValueError("local report requires kind local-acceptance and status passed")
        mode = report["contentMode"]
        if mode not in ("demo", "formal"):
            raise ValueError("local contentMode must be demo or formal")
        report_id = report["reportId"]
        if (not isinstance(report_id, str) or not REPORT_ID.fullmatch(report_id)
                or report_id != report_path.parent.name):
            raise ValueError("local reportId must match its release directory")
        _text(report["note"], "local note")
        preview = _preview_origin(report["previewOrigin"])
        registry, contacts = content_gate(
            root, (root / "docs/site/content.md").read_text(encoding="utf-8"), content_readiness, mode)
        build = _object(report["build"], {"command", "environment", "exitCode"}, "local build")
        _text(build["command"], "local build command")
        _text(build["environment"], "local build environment")
        if type(build["exitCode"]) is not int or build["exitCode"] != 0:
            raise ValueError("local build requires exitCode 0")
        inputs, input_identities = _candidate_inputs(root)
        if report["inputs"] != inputs:
            raise ValueError("local inputs are stale or incomplete")
        artifact = _object(report["artifact"], {"path", "sha256"}, "local artifact")
        if artifact["path"] != runtime["artifactPath"]:
            raise ValueError("local artifact path must match runtime artifactPath")
        output = _project_path(root, artifact["path"])
        if not output.is_dir() or not (output / "index.html").is_file():
            raise ValueError("local artifact requires a directory with root index.html")
        artifact_hash = sha256_artifact(output)
        if artifact["sha256"] != artifact_hash:
            raise ValueError("local artifact sha256 does not match current bytes")
        _system_outputs(output, profile, system_outputs)
        for entry in registry["items"]:
            if entry["status"] != "removed":
                for relative_path in entry["artifactPaths"]:
                    target = _project_path(output, relative_path)
                    if not target.is_file():
                        raise ValueError("demo registry artifact path must be a file")
        issues = _artifact_placeholder_errors(output, allowed_origin=preview, demo_contacts=contacts)
        if issues:
            raise ValueError("; ".join(issues))
        _pages(output, report["pages"], families, profile)
        plan = page_plan(root, (root / "docs/site/structure.md").read_text(encoding="utf-8"),
                         profile, families)
        _block_coverage(output, report["blockCoverage"], plan, profile)
        source = _object(report["source"], {"commit", "sha256"}, "local source")
        if source["commit"] is not None and (not isinstance(source["commit"], str) or
                                            not re.fullmatch(r"[a-fA-F0-9]{7,64}", source["commit"])):
            raise ValueError("local source commit must be null or a hexadecimal revision")
        source_hash = sha256_source(root, artifact["path"])
        if source["sha256"] != source_hash:
            raise ValueError("local source sha256 does not match current project inputs")
        evidence = _checks(report_path, report["checks"], profile)
        from block_review import review_errors
        review_errors(root, output, plan, report["blockCoverage"], report_path, report["checks"])
        _deferred(report["deferred"])
        if (not isinstance(report["remainingRisks"], list) or
                any(not isinstance(value, str) or not value.strip() for value in report["remainingRisks"])):
            raise ValueError("local remainingRisks must be a string list")
        # 尾部复读保证持久变化被发现；这不是文件系统事务或证据真实性验证。
        final_inputs, final_identities = _candidate_inputs(root)
        if final_inputs != inputs or final_identities != input_identities:
            raise ValueError("local inputs changed during audit")
        if sha256_artifact(output) != artifact_hash or sha256_source(root, artifact["path"]) != source_hash:
            raise ValueError("local source or artifact changed during audit")
        for path, file_id, digest in evidence:
            ensure_plain_path(path)
            if _file_identity(path) != file_id or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError("local evidence changed during audit")
        ensure_plain_path(report_path)
        if _file_identity(report_path) != identity or report_path.read_bytes() != raw:
            raise ValueError("local report changed during audit")
        return [], relative
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return [str(exc)], relative
