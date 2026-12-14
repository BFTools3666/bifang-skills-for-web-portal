"""按明确阶段审计下游网站事实，不把工程自检冒充网站完成或上线。"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import urlsplit

from artifact_content import _artifact_placeholder_errors, _placeholder_issue
from analytics_config import _https_origin, normalize_analytics
from harness_files import ensure_plain_path
from site_profile import normalize_profile
from validate_harness import validate
from site_quality import page_plan, visual_intent, content_gate, demo_registry


STAGES = ("configured", "content", "implemented", "local", "candidate")
SYSTEM_OUTPUT_IDS = (
    "notFound", "sitemap", "robots", "feed", "search", "pwa",
    "securityTxt", "adsTxt", "extraErrorPages",
)
SYSTEM_OUTPUT_MARKER = re.compile(
    r"<!--\s*harness-system-outputs:v1\s*(\{.*?\})\s*-->", re.DOTALL,
)
PAGE_FAMILIES_MARKER = re.compile(
    r"<!--\s*harness-page-families:v1\s*(\{.*?\})\s*-->", re.DOTALL,
)
CONTENT_READINESS_MARKER = re.compile(
    r"<!--\s*harness-content-readiness:v1\s*(\{.*?\})\s*-->", re.DOTALL,
)
RUNTIME_MARKER = re.compile(
    r"<!--\s*harness-runtime:v2\s*(\{.*?\})\s*-->", re.DOTALL,
)
RUNTIME_ARTIFACTS = {"hugo": "public", "plain-static": "dist"}
PAGE_FAMILY_IDS = (
    "home", "products-services", "about", "contact", "faq", "careers", "privacy",
    "terms", "submission-result", "features", "pricing", "articles", "case-studies",
    "news", "partners", "help-center", "downloads", "changelog",
)
READINESS_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
HEX_64 = re.compile(r"[a-f0-9]{64}")
CANDIDATE_INPUTS = (
    ("siteProfileSha256", ".harness/site-profile.json"),
    ("analyticsSha256", ".harness/analytics.json"),
    ("structureSha256", "docs/site/structure.md"),
    ("runtimeSha256", "docs/site/runtime.md"),
)
def _localized_output_paths(profile: dict, filename: str) -> set[str]:
    """返回配置语言策略允许的根或一级语言目录公开路径。"""
    paths = {filename}
    if profile["multilingual"]:
        paths.update(f"{language.lower()}/{filename}" for language in profile["languages"])
    return paths


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    """拒绝重复 JSON 字段，避免后一个值静默覆盖审计事实。"""
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field: {key}")
        result[key] = value
    return result


def _read_json(path: Path) -> object:
    """只读取普通 UTF-8 JSON 文件，并拒绝重复字段。"""
    ensure_plain_path(path)
    if not path.is_file():
        raise ValueError(f"missing regular file: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_strict_object)


def _posix_parts(relative: object) -> tuple[str, ...]:
    """校验无别名、盘符、ADS 或父级跳转的规范 POSIX 相对路径。"""
    if (not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative
            or any(ord(char) < 32 for char in relative)):
        raise ValueError("path must be a nonempty project-relative POSIX path")
    raw_parts = relative.split("/")
    path = PurePosixPath(relative)
    if path.is_absolute() or any(part in ("", ".", "..") for part in raw_parts):
        raise ValueError("path must stay within the project without aliases")
    return tuple(path.parts)


def _project_path(root: Path, relative: object, *, must_exist: bool = True) -> Path:
    """把清单中的相对路径限制在项目根内。"""
    path = root.joinpath(*_posix_parts(relative))
    ensure_plain_path(path)
    resolved = path.resolve(strict=False)
    if not resolved.is_relative_to(root):
        raise ValueError("path escapes the project")
    if must_exist and not path.exists():
        raise ValueError(f"path does not exist: {relative}")
    return path


def normalize_system_outputs(value: object, page_structure: str) -> dict:
    """校验已物化的系统输出决定，默认来源还必须符合当时页面结构。"""
    if not isinstance(value, dict) or set(value) != {"schemaVersion", "source", "outputs"}:
        raise ValueError("system outputs require only schemaVersion, source and outputs")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1:
        raise ValueError("system outputs schemaVersion 1 required")
    source = value["source"]
    if source not in ("default", "user"):
        raise ValueError("system outputs source must be default or user")
    outputs = value["outputs"]
    if not isinstance(outputs, dict) or set(outputs) != set(SYSTEM_OUTPUT_IDS):
        raise ValueError("system outputs must contain the exact supported output IDs")
    if any(outputs[key] not in ("adopt", "omit") for key in SYSTEM_OUTPUT_IDS):
        raise ValueError("each system output decision must be adopt or omit")
    normalized = {key: outputs[key] for key in SYSTEM_OUTPUT_IDS}
    if source == "default":
        primary = "adopt" if page_structure == "multi-page" else "omit"
        expected = {
            key: primary if key in ("notFound", "sitemap", "robots") else "omit"
            for key in SYSTEM_OUTPUT_IDS
        }
        if normalized != expected:
            raise ValueError("default system outputs do not match the configured pageStructure")
    return {"schemaVersion": 1, "source": source, "outputs": normalized}


def parse_system_outputs(text: str, page_structure: str) -> dict:
    """从 structure.md 的唯一标记中读取系统输出决定。"""
    matches = SYSTEM_OUTPUT_MARKER.findall(text)
    if len(matches) != 1:
        raise ValueError("structure.md must contain exactly one harness-system-outputs:v1 marker")
    value = json.loads(matches[0], object_pairs_hook=_strict_object)
    return normalize_system_outputs(value, page_structure)


def normalize_page_families(value: object) -> dict:
    """校验所有固定页面族都已被精确物化，且首页不会被省略。"""
    if not isinstance(value, dict) or set(value) != {"schemaVersion", "families"}:
        raise ValueError("page families require only schemaVersion and families")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1:
        raise ValueError("page families schemaVersion 1 required")
    families = value["families"]
    if not isinstance(families, dict) or set(families) != set(PAGE_FAMILY_IDS):
        raise ValueError("page families must contain the exact supported family IDs")
    if any(families[family_id] not in ("omit", "compact", "complete")
           for family_id in PAGE_FAMILY_IDS):
        raise ValueError("each page family choice must be omit, compact or complete")
    if families["home"] == "omit":
        raise ValueError("home page family must not be omitted")
    return {
        "schemaVersion": 1,
        "families": {family_id: families[family_id] for family_id in PAGE_FAMILY_IDS},
    }


def parse_page_families(text: str) -> dict:
    """从 structure.md 的唯一标记中读取页面族选择。"""
    matches = PAGE_FAMILIES_MARKER.findall(text)
    if len(matches) != 1:
        raise ValueError("structure.md must contain exactly one harness-page-families:v1 marker")
    value = json.loads(matches[0], object_pairs_hook=_strict_object)
    return normalize_page_families(value)


def _readiness_items(value: object, field: str, statuses: tuple[str, ...],
                     seen_ids: set[str]) -> list[dict]:
    """校验一个内容跟进列表，并跨列表拒绝重复稳定 ID。"""
    if not isinstance(value, list):
        raise ValueError(f"content readiness {field} must be a list")
    if not value:
        raise ValueError(f"content readiness {field} must be a nonempty list")
    normalized: list[dict] = []
    expected = ({"id", "status", "question", "answer"}
                if field == "followUpQuestions" else {"id", "status", "location", "issue"})
    for item in value:
        if not isinstance(item, dict) or set(item) != expected:
            raise ValueError(f"each content readiness {field} item must contain the exact supported fields")
        item_id = item.get("id")
        if (not isinstance(item_id, str) or not READINESS_ID.fullmatch(item_id)
                or item_id in seen_ids):
            raise ValueError("content readiness IDs must be globally unique lowercase ASCII identifiers")
        seen_ids.add(item_id)
        status = item.get("status")
        if status not in statuses:
            raise ValueError(f"content readiness {field} has an unsupported status")
        if field == "followUpQuestions":
            question, answer = item.get("question"), item.get("answer")
            if not isinstance(question, str) or not question.strip():
                raise ValueError("each follow-up question requires nonempty question text")
            if not isinstance(answer, str):
                raise ValueError("each follow-up answer must be a string")
            if status in ("answered", "not-applicable") and not answer.strip():
                raise ValueError(f"follow-up status {status} requires a nonempty answer")
            normalized.append({"id": item_id, "status": status,
                               "question": question.strip(), "answer": answer.strip()})
        else:
            location, issue = item.get("location"), item.get("issue")
            if (not isinstance(location, str) or not location.strip()
                    or not isinstance(issue, str) or not issue.strip()):
                raise ValueError(f"each content readiness {field} item requires location and issue")
            normalized.append({"id": item_id, "status": status,
                               "location": location.strip(), "issue": issue.strip()})
    return normalized


def normalize_content_readiness(value: object) -> dict:
    """校验内容来源、追问、必须修改项和预览调整项的完整结构。"""
    fields = {
        "schemaVersion", "sourceDescription", "followUpQuestions",
        "mustChange", "previewAdjustments",
    }
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("content readiness must contain the exact supported fields")
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 1:
        raise ValueError("content readiness schemaVersion 1 required")
    source = value["sourceDescription"]
    if not isinstance(source, dict) or set(source) != {"status", "text"}:
        raise ValueError("sourceDescription requires only status and text")
    text = source.get("text")
    if source.get("status") != "provided" or not isinstance(text, str) or len(text.strip()) < 8:
        raise ValueError("sourceDescription requires status provided and at least 8 nonblank characters")
    seen_ids: set[str] = set()
    follow_ups = _readiness_items(
        value["followUpQuestions"], "followUpQuestions",
        ("open", "answered", "not-applicable"), seen_ids,
    )
    must_change = _readiness_items(
        value["mustChange"], "mustChange", ("open", "resolved", "removed"), seen_ids,
    )
    preview = _readiness_items(
        value["previewAdjustments"], "previewAdjustments",
        ("open", "resolved", "accepted"), seen_ids,
    )
    return {
        "schemaVersion": 1,
        "sourceDescription": {"status": "provided", "text": text.strip()},
        "followUpQuestions": follow_ups,
        "mustChange": must_change,
        "previewAdjustments": preview,
    }


def parse_content_readiness(text: str) -> dict:
    """从 content.md 的唯一标记中读取内容准备状态。"""
    matches = CONTENT_READINESS_MARKER.findall(text)
    if len(matches) != 1:
        raise ValueError("content.md must contain exactly one harness-content-readiness:v1 marker")
    value = json.loads(matches[0], object_pairs_hook=_strict_object)
    return normalize_content_readiness(value)


def normalize_runtime(value: object, method: str) -> dict:
    """把运行时事实绑定到已选方法的固定独立产物目录。"""
    fields = {"schemaVersion", "method", "artifactPath", "productionOrigin"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError(
            "runtime facts require only schemaVersion, method, artifactPath and productionOrigin"
        )
    if type(value["schemaVersion"]) is not int or value["schemaVersion"] != 2:
        raise ValueError("runtime facts schemaVersion 2 required")
    if method not in RUNTIME_ARTIFACTS or value["method"] != method:
        raise ValueError("runtime facts method must match the configured site method")
    expected = RUNTIME_ARTIFACTS[method]
    if value["artifactPath"] != expected:
        raise ValueError(f"runtime artifactPath for {method} must be {expected}")
    _posix_parts(value["artifactPath"])
    raw_origin = value["productionOrigin"]
    origin = None if raw_origin is None else _https_origin(raw_origin)
    return {"schemaVersion": 2, "method": method, "artifactPath": expected,
            "productionOrigin": origin}


def parse_runtime(text: str, method: str) -> dict:
    """从 runtime.md 的唯一机器块读取方法和固定产物目录。"""
    matches = RUNTIME_MARKER.findall(text)
    if len(matches) != 1:
        raise ValueError("runtime.md must contain exactly one harness-runtime:v2 marker")
    value = json.loads(matches[0], object_pairs_hook=_strict_object)
    return normalize_runtime(value, method)


def _site_document(root: Path, relative: str, template: str | None = None) -> str:
    """要求阶段文档真实存在且不是未填写的原始模板。"""
    path = _project_path(root, relative)
    if not path.is_file():
        raise ValueError(f"not a regular file: {relative}")
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(f"empty site document: {relative}")
    if template is not None:
        template_text = _project_path(root, template).read_text(encoding="utf-8-sig")
        if text.strip() == template_text.strip():
            raise ValueError(f"site document is still the unfilled template: {relative}")
    return text


def sha256_artifact(path: Path) -> str:
    """计算候选文件或目录的稳定摘要；目录按相对路径和文件摘要排序绑定。"""
    ensure_plain_path(path)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if not path.is_dir():
        raise ValueError("candidate artifact must be a regular file or directory")
    digest = hashlib.sha256()
    items = sorted(path.rglob("*"), key=lambda item: item.relative_to(path).as_posix())
    for item in items:
        ensure_plain_path(item)
    files = [item for item in items if item.is_file()]
    if not files:
        raise ValueError("candidate artifact directory must contain at least one file")
    for item in files:
        relative = item.relative_to(path).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        digest.update(hashlib.sha256(item.read_bytes()).digest())
        digest.update(b"\0")
    return digest.hexdigest()


def sha256_source(root: Path, artifact_relative: str) -> str:
    """绑定当前项目源码树，排除候选证据、依赖缓存和已单独摘要的产物目录。"""
    root = root.resolve()
    artifact_parts = _posix_parts(artifact_relative)
    transient_roots = {
        ".git", "release", "node_modules", ".venv", "test-results", "playwright-report",
    }
    files: list[Path] = []
    for item in root.rglob("*"):
        relative = item.relative_to(root)
        parts = relative.parts
        if (parts[:len(artifact_parts)] == artifact_parts or parts[0] in transient_roots
                or "__pycache__" in parts or item.suffix == ".pyc"):
            continue
        ensure_plain_path(item)
        if item.is_file():
            files.append(item)
    if not files:
        raise ValueError("source inventory must contain at least one file")
    digest = hashlib.sha256()
    for item in sorted(files, key=lambda value: value.relative_to(root).as_posix()):
        relative = item.relative_to(root).as_posix().encode("utf-8")
        digest.update(relative)
        digest.update(b"\0")
        digest.update(hashlib.sha256(item.read_bytes()).digest())
        digest.update(b"\0")
    return digest.hexdigest()


def _file_identity(path: Path) -> tuple[int, int]:
    """使用宿主文件身份识别大小写别名和硬链接。"""
    info = path.stat()
    return info.st_dev, info.st_ino


def _candidate_inputs(root: Path) -> tuple[dict[str, str], dict[str, tuple[int, int]]]:
    """读取候选显式输入的摘要和物理文件身份。"""
    hashes: dict[str, str] = {}
    identities: dict[str, tuple[int, int]] = {}
    for key, relative in CANDIDATE_INPUTS:
        path = _project_path(root, relative)
        if not path.is_file():
            raise ValueError(f"candidate input must be a regular file: {relative}")
        identities[key] = _file_identity(path)
        hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes, identities


def _hugo_configuration(root: Path) -> str | None:
    """定位 Hugo 支持的项目级或 config/_default 配置入口。"""
    names = ("hugo.toml", "hugo.yaml", "hugo.yml", "hugo.json",
             "config.toml", "config.yaml", "config.yml", "config.json")
    candidates = [*(root / name for name in names),
                  *(root / "config" / "_default" / name for name in names)]
    for path in candidates:
        ensure_plain_path(path)
        if path.is_file() and path.read_bytes().strip():
            return path.relative_to(root).as_posix()
    return None


def _integration_errors(root: Path, profile: dict, analytics: dict) -> list[str]:
    """检查启用的分析配置已安装且仍绑定当前配置和页面入口。"""
    from integrate_analytics import inspect_integration

    manifest = root / ".harness" / "analytics-integration.json"
    managed = (root / "static/harness/analytics.js" if profile["method"] == "hugo"
               else root / "assets/harness/analytics.js")
    if not analytics["enabled"] and not manifest.exists() and not managed.exists():
        return []
    inspection = inspect_integration(root)
    if inspection.get("status") != "current":
        errors = inspection.get("errors") or [
            "analytics integration is not current for the selected method and configuration",
        ]
        return [str(error) for error in errors]
    return []


def _candidate_errors(root: Path, profile: dict, analytics: dict, runtime: dict,
                      system_outputs: dict, content_readiness: dict,
                      candidate_path: Path | None, *, allowed_content_ids=frozenset(),
                      demo_contacts=None) -> tuple[list[str], str | None]:
    """检查真实候选清单已完成，并让已选能力具有对应通过证据。"""
    errors: list[str] = []
    if candidate_path is None:
        candidates = sorted((root / "release").glob("*/manifest.json"))
        if len(candidates) != 1:
            return ["candidate stage requires --candidate or exactly one release/*/manifest.json"], None
        candidate_path = candidates[0]
    elif not candidate_path.is_absolute():
        candidate_path = root / candidate_path
    try:
        production_origin = runtime["productionOrigin"]
        if production_origin is None:
            raise ValueError("candidate stage requires a non-null runtime productionOrigin")
        if analytics["enabled"] and production_origin not in analytics["productionOrigins"]:
            raise ValueError("runtime productionOrigin must be listed in analytics productionOrigins")
        open_ids = [
            item["id"]
            for field in ("followUpQuestions", "mustChange", "previewAdjustments")
            for item in content_readiness[field]
            if item["status"] == "open" and
            (field == "previewAdjustments" or item["id"] not in allowed_content_ids)
        ]
        if open_ids:
            raise ValueError(
                "candidate content readiness contains open items: " + ", ".join(open_ids)
            )
        ensure_plain_path(candidate_path)
        candidate_path = candidate_path.resolve()
        if not candidate_path.is_relative_to(root) or candidate_path.name != "manifest.json":
            raise ValueError("candidate manifest must be a manifest.json inside the project")
        if candidate_path.parent.parent != root / "release":
            raise ValueError("candidate manifest must use release/<candidate-id>/manifest.json")
        manifest_identity = _file_identity(candidate_path)
        manifest_bytes = candidate_path.read_bytes()
        manifest = json.loads(manifest_bytes.decode("utf-8-sig"),
                              object_pairs_hook=_strict_object)
        manifest_fields = {
            "schemaVersion", "candidateId", "status", "source", "inputs", "build",
            "artifact", "checks", "remainingRisks", "note",
        }
        if not isinstance(manifest, dict) or set(manifest) != manifest_fields:
            raise ValueError("candidate manifest must contain the exact supported fields")
        if type(manifest.get("schemaVersion")) is not int or manifest.get("schemaVersion") != 1:
            raise ValueError("candidate manifest schemaVersion 1 required")
        candidate_id = manifest.get("candidateId")
        if (not isinstance(candidate_id, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", candidate_id)
                or candidate_id != candidate_path.parent.name):
            raise ValueError("candidateId must be safe and match its release directory")
        if manifest.get("status") != "passed":
            raise ValueError("candidate status must be passed")
        if not isinstance(manifest.get("note"), str) or not manifest["note"].strip():
            raise ValueError("candidate note must be a nonempty string")
        build = manifest.get("build")
        if (not isinstance(build, dict)
                or set(build) != {"command", "environment", "exitCode"}):
            raise ValueError("candidate build must contain the exact supported fields")
        if (not isinstance(build.get("command"), str)
                or not build["command"].strip() or not isinstance(build.get("environment"), str)
                or not build["environment"].strip() or type(build.get("exitCode")) is not int
                or build.get("exitCode") != 0):
            raise ValueError("candidate build requires command, environment and exitCode 0")
        inputs = manifest.get("inputs")
        expected_inputs, input_identities = _candidate_inputs(root)
        if inputs != expected_inputs:
            raise ValueError("candidate inputs are stale or incomplete")
        artifact = manifest.get("artifact")
        if (not isinstance(artifact, dict)
                or set(artifact) != {"path", "sha256", "deploymentId"}):
            raise ValueError("candidate artifact must contain the exact supported fields")
        if not HEX_64.fullmatch(str(artifact.get("sha256", ""))):
            raise ValueError("candidate artifact requires a lowercase sha256")
        deployment_id = artifact["deploymentId"]
        if (deployment_id is not None
                and (not isinstance(deployment_id, str) or not deployment_id.strip())):
            raise ValueError("candidate artifact deploymentId must be null or a nonempty string")
        artifact_relative = artifact.get("path")
        _posix_parts(artifact_relative)
        if artifact_relative != runtime["artifactPath"]:
            raise ValueError("candidate artifact path must match runtime artifactPath")
        artifact_path = _project_path(root, artifact_relative)
        if not artifact_path.is_dir() or not (artifact_path / "index.html").is_file():
            raise ValueError("candidate artifact must be a directory with a root index.html")
        artifact_hash = sha256_artifact(artifact_path)
        if artifact_hash != artifact["sha256"]:
            raise ValueError("candidate artifact sha256 does not match current bytes")
        output_files = {
            item.relative_to(artifact_path).as_posix()
            for item in artifact_path.rglob("*") if item.is_file()
        }
        not_found_paths = _localized_output_paths(profile, "404.html")
        sitemap_paths = _localized_output_paths(profile, "sitemap.xml")
        observable_outputs = {
            "notFound": not output_files.isdisjoint(not_found_paths),
            "sitemap": not output_files.isdisjoint(sitemap_paths),
            "robots": "robots.txt" in output_files,
        }
        for output_id, present in observable_outputs.items():
            expected = system_outputs["outputs"][output_id] == "adopt"
            if present != expected:
                action = "present" if expected else "absent"
                raise ValueError(
                    f"candidate system output {output_id} must be {action} according to structure.md"
                )
        placeholder_errors = _artifact_placeholder_errors(artifact_path, demo_contacts=demo_contacts)
        if placeholder_errors:
            raise ValueError("; ".join(placeholder_errors))
        source = manifest.get("source")
        if not isinstance(source, dict) or set(source) != {"commit", "sha256"}:
            raise ValueError("candidate source requires only commit and sha256")
        commit, source_hash = source["commit"], source["sha256"]
        if commit is not None and (not isinstance(commit, str)
                                   or not re.fullmatch(r"[a-fA-F0-9]{7,64}", commit)):
            raise ValueError("candidate source commit must be null or a hexadecimal revision")
        if not isinstance(source_hash, str) or not HEX_64.fullmatch(source_hash):
            raise ValueError("candidate source requires a lowercase sha256")
        current_source_hash = sha256_source(root, artifact_relative)
        if source_hash != current_source_hash:
            raise ValueError("candidate source sha256 does not match current project inputs")
        checks = manifest.get("checks")
        if not isinstance(checks, list) or not checks:
            raise ValueError("candidate checks must be a nonempty list")
        seen: set[str] = set()
        passed: set[str] = set()
        claimed_evidence: set[tuple[int, int]] = {manifest_identity}
        evidence_snapshots: list[tuple[Path, tuple[int, int], str]] = []
        for check in checks:
            if (not isinstance(check, dict)
                    or set(check) != {"id", "status", "environment", "observation", "evidence"}):
                raise ValueError("each candidate check must contain the exact supported fields")
            check_id = check.get("id")
            if (not isinstance(check_id, str)
                    or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", check_id)
                    or check_id in seen):
                raise ValueError("candidate check IDs must be unique lowercase ASCII identifiers")
            seen.add(check_id)
            status = check.get("status")
            if status not in ("passed", "not-applicable"):
                raise ValueError(f"candidate check is not complete: {check_id}")
            if not isinstance(check.get("environment"), str) or not check["environment"].strip():
                raise ValueError(f"candidate check lacks environment: {check_id}")
            if not isinstance(check.get("observation"), str) or not check["observation"].strip():
                raise ValueError(f"candidate check lacks observation: {check_id}")
            evidence = check.get("evidence")
            if not isinstance(evidence, list):
                raise ValueError(f"candidate check evidence must be a list: {check_id}")
            if status == "passed" and not evidence:
                raise ValueError(f"passed candidate check requires evidence: {check_id}")
            for entry in evidence:
                if not isinstance(entry, dict) or set(entry) != {"path", "sha256"}:
                    raise ValueError(f"candidate evidence requires path and sha256: {check_id}")
                relative = entry["path"]
                parts = _posix_parts(relative)
                evidence_path = candidate_path.parent.joinpath(*parts)
                ensure_plain_path(evidence_path)
                evidence_path = evidence_path.resolve(strict=False)
                if (not evidence_path.is_relative_to(candidate_path.parent)
                        or not evidence_path.is_file()):
                    raise ValueError(f"missing or escaping candidate evidence: {check_id}")
                identity = _file_identity(evidence_path)
                if identity in claimed_evidence:
                    raise ValueError(f"candidate evidence must be unique and separate: {check_id}")
                claimed_evidence.add(identity)
                content = evidence_path.read_bytes()
                if not content:
                    raise ValueError(f"candidate evidence must be nonempty: {check_id}")
                content_hash = hashlib.sha256(content).hexdigest()
                if (not isinstance(entry["sha256"], str)
                        or not HEX_64.fullmatch(entry["sha256"])
                        or content_hash != entry["sha256"]):
                    raise ValueError(f"candidate evidence sha256 does not match: {check_id}")
                evidence_snapshots.append((evidence_path, identity, content_hash))
            if status == "passed":
                passed.add(check_id)
        required = {
            "content", "navigation", "responsive", "accessibility", "seo",
            "system-outputs", "analytics", "performance", "build",
            "module-components", "delivery",
        }
        if profile["multilingual"]:
            required.add("multilingual")
        missing = sorted(required - passed)
        if missing:
            raise ValueError("candidate lacks passed required checks: " + ", ".join(missing))
        risks = manifest.get("remainingRisks")
        if (not isinstance(risks, list)
                or any(not isinstance(item, str) or not item.strip() for item in risks)):
            raise ValueError("candidate remainingRisks must be a string list")

        final_inputs, final_input_identities = _candidate_inputs(root)
        if final_inputs != expected_inputs or final_input_identities != input_identities:
            raise ValueError("candidate inputs changed during audit")
        if sha256_artifact(artifact_path) != artifact_hash:
            raise ValueError("candidate artifact changed during audit")
        if sha256_source(root, artifact_relative) != current_source_hash:
            raise ValueError("candidate source changed during audit")
        for evidence_path, identity, content_hash in evidence_snapshots:
            ensure_plain_path(evidence_path)
            if (not evidence_path.is_file() or _file_identity(evidence_path) != identity
                    or hashlib.sha256(evidence_path.read_bytes()).hexdigest() != content_hash):
                raise ValueError("candidate evidence changed during audit")
        ensure_plain_path(candidate_path)
        if (_file_identity(candidate_path) != manifest_identity
                or candidate_path.read_bytes() != manifest_bytes):
            raise ValueError("candidate manifest changed during audit")
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        errors.append(str(exc))
    return errors, candidate_path.relative_to(root).as_posix() if candidate_path and candidate_path.is_relative_to(root) else None


def audit(root: Path, stage: str, candidate_path: Path | None = None) -> dict:
    """返回可机器读取的阶段结果；只审计，不创建、构建、联网或发布。"""
    if stage not in STAGES:
        raise ValueError("stage must be configured, content, implemented, local or candidate")
    ensure_plain_path(root.absolute())
    root = root.resolve()
    checks: list[dict[str, str]] = []

    engineering_errors = validate(root)
    if engineering_errors:
        checks.append({"id": "engineering", "status": "failed",
                       "observation": "; ".join(engineering_errors)})
        return {"schemaVersion": 1, "status": "failed", "requestedStage": stage,
                "reachedStage": None, "candidate": None, "checks": checks}
    metadata = _read_json(root / "harness.json")
    if not isinstance(metadata, dict) or metadata.get("kind") != "project":
        checks.append({"id": "engineering", "status": "failed",
                       "observation": "site audit is only available in a downstream project"})
        return {"schemaVersion": 1, "status": "failed", "requestedStage": stage,
                "reachedStage": None, "candidate": None, "checks": checks}
    checks.append({"id": "engineering", "status": "passed",
                   "observation": "project engineering files are valid"})
    profile = normalize_profile(_read_json(root / ".harness" / "site-profile.json"))
    analytics = normalize_analytics(_read_json(root / ".harness" / "analytics.json"))
    reached: str | None = None
    candidate_relative: str | None = None
    runtime: dict | None = None
    system_outputs: dict | None = None
    content_readiness: dict | None = None

    configured_errors: list[str] = []
    if profile["status"] != "configured":
        configured_errors.append("site profile is still draft")
    else:
        try:
            _site_document(root, "docs/site/brief.md", "templates/brief.md")
        except (OSError, TypeError, ValueError) as exc:
            configured_errors.append(str(exc))
    if configured_errors:
        checks.append({"id": "configured", "status": "failed",
                       "observation": "; ".join(configured_errors)})
    else:
        checks.append({"id": "configured", "status": "passed",
                       "observation": "site choices and a filled Brief are configured"})
        reached = "configured"
    if reached != "configured" or stage == "configured":
        return {"schemaVersion": 1, "status": "passed" if reached == stage else "failed",
                "requestedStage": stage, "reachedStage": reached, "candidate": None, "checks": checks}

    content_errors: list[str] = []
    try:
        structure = _site_document(root, "docs/site/structure.md", "templates/content-structure.md")
        system_outputs = parse_system_outputs(structure, profile["pageStructure"])
        page_families = parse_page_families(structure)
        content_text = _site_document(root, "docs/site/content.md", "templates/content.md")
        content_readiness = parse_content_readiness(content_text)
        page_plan(root, structure, profile, page_families)
        demo_registry(root, content_text, content_readiness)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        content_errors.append(str(exc))
    if content_errors:
        checks.append({"id": "content", "status": "failed", "observation": "; ".join(content_errors)})
    else:
        checks.append({"id": "content", "status": "passed",
                       "observation": "Brief, final structure and materialized system outputs are present"})
        reached = "content"
    if reached != "content" or stage == "content":
        return {"schemaVersion": 1, "status": "passed" if reached == stage else "failed",
                "requestedStage": stage, "reachedStage": reached, "candidate": None, "checks": checks}

    implementation_errors: list[str] = []
    try:
        design = _site_document(root, "docs/site/design.md", "templates/design.md")
        visual_intent(design)
        runtime_text = _site_document(root, "docs/site/runtime.md", "templates/runtime.md")
        runtime = parse_runtime(runtime_text, profile["method"])
        if (runtime["productionOrigin"] is not None and analytics["enabled"]
                and runtime["productionOrigin"] not in analytics["productionOrigins"]):
            raise ValueError("runtime productionOrigin must be listed in analytics productionOrigins")
        if profile["method"] == "hugo":
            if _hugo_configuration(root) is None:
                raise ValueError("implemented Hugo site requires a Hugo configuration file")
        elif profile["method"] == "plain-static":
            index = _project_path(root, "index.html")
            if not index.is_file() or not index.read_text(encoding="utf-8-sig").strip():
                raise ValueError("implemented plain-static site requires a nonempty index.html")
        implementation_errors.extend(_integration_errors(root, profile, analytics))
        if analytics["enabled"]:
            _site_document(root, "docs/site/conversion.md", "templates/conversion.md")
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        implementation_errors.append(str(exc))
    if implementation_errors:
        checks.append({"id": "implemented", "status": "failed",
                       "observation": "; ".join(implementation_errors)})
    else:
        checks.append({"id": "implemented", "status": "passed",
                       "observation": "runtime facts, method anchor and selected analytics integration are present"})
        reached = "implemented"
    if reached != "implemented" or stage == "implemented":
        return {"schemaVersion": 1, "status": "passed" if reached == stage else "failed",
                "requestedStage": stage, "reachedStage": reached, "candidate": None, "checks": checks}

    if stage == "local":
        from local_acceptance import local_errors

        local_failures, local_relative = local_errors(
            root, profile, runtime, system_outputs, content_readiness, page_families, candidate_path,
        )
        checks.append({"id": "local", "status": "failed" if local_failures else "passed",
                       "observation": "; ".join(local_failures) if local_failures else
                       "local report, selected page coverage and bound evidence are complete; not release eligible"})
        if not local_failures:
            content_doc = (root / "docs/site/content.md").read_text(encoding="utf-8")
            demo_items = demo_registry(root, content_doc, content_readiness)["items"]
            ids = [e["id"] for e in demo_items if e["status"] == "simulated"]
            mode = _read_json(root / local_relative).get("contentMode", "formal")
            if ids:
                checks[-1]["observation"] += (
                    "; Demo content remains: " if mode == "demo" else
                    "; retained simulated content by explicit acceptance exception: ") + ", ".join(ids)
        return {"schemaVersion": 1, "status": "failed" if local_failures else "passed",
                "requestedStage": stage, "reachedStage": reached if local_failures else "local",
                "candidate": None, "localAcceptance": local_relative, "releaseEligible": False,
                "checks": checks}

    if runtime is None or system_outputs is None or content_readiness is None:
        candidate_errors = [
            "candidate stage requires parsed runtime, system output and content readiness facts"
        ]
    else:
        try:
            registry, demo_contacts = content_gate(
                root, (root / "docs/site/content.md").read_text(encoding="utf-8"),
                content_readiness, "formal", purpose="publication")
            retained = [e for e in registry["items"] if e["status"] == "simulated"]
            allowed_ids = {i for e in retained for i in e["readinessIds"]}
        except (OSError, TypeError, ValueError) as exc:
            checks.append({"id": "candidate", "status": "failed", "observation": str(exc)})
            return {"schemaVersion": 1, "status": "failed", "requestedStage": stage,
                    "reachedStage": reached, "candidate": None, "checks": checks}
        candidate_errors, candidate_relative = _candidate_errors(
            root, profile, analytics, runtime, system_outputs, content_readiness, candidate_path,
            allowed_content_ids=allowed_ids, demo_contacts=demo_contacts,
        )
    if candidate_errors:
        checks.append({"id": "candidate", "status": "failed",
                       "observation": "; ".join(candidate_errors)})
    else:
        checks.append({"id": "candidate", "status": "passed",
                       "observation": "candidate manifest and required passed evidence are complete" +
                       ("; retained simulated content by explicit publication exception: " +
                        ", ".join(e["id"] for e in retained) if retained else "")})
        reached = "candidate"
    return {"schemaVersion": 1, "status": "passed" if reached == stage else "failed",
            "requestedStage": stage, "reachedStage": reached,
            "candidate": candidate_relative, "checks": checks}


def main() -> int:
    """打印稳定 JSON，并以非零退出表示尚未达到所请求阶段。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--stage", choices=STAGES, required=True)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.project_root, args.stage, args.candidate)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "passed" else 1
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"schemaVersion": 1, "status": "failed", "reason": str(exc)},
                         ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
