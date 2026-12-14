"""将最低内容要求绑定到实际HTML和桌面/窄屏复核证据；不自动宣称视觉通过。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from block_dom import Document, has_control, has_media, heading_text, normalize
from harness_files import ensure_plain_path
from site_quality import blueprint, catalog, fields, marker, text, version


def specs_for(root, plan):
    """仅展开本次选中的区块，复用同一份类型合并规则。"""
    data = catalog(root)
    return {(family, b["id"]): b for family, spec in plan["families"].items()
            for b in blueprint(data, plan["siteType"], family)["blocks"]
            if b["id"] in {entry["id"] for entry in spec["blocks"]}}


def scaffold(root, plan, coverage, artifact=None):
    """自动列齐检查项，所有结果留待实测；不会替用户制造 passed。"""
    specs = specs_for(root, plan)
    result = {"schemaVersion": 1, "reviewer": "", "method": "", "recordedAt": "", "entries": [
        {"familyId": entry["familyId"], "blockId": entry["blockId"], "language": entry["language"],
         "status": "not-run", "criteria": {item["id"]: {"targets": [], "observation": ""}
             for item in specs[(entry["familyId"], entry["blockId"])]["minimum"]},
         "layout": {view: {"evidence": "", "viewport": "", "observation": ""}
                    for view in ("desktop", "mobile")}, "planDeviation": ""}
        for entry in coverage]}
    if artifact is not None:
        documents = {}
        for entry, location in zip(result["entries"], coverage):
            path = _safe_file(artifact, location["path"])
            if path not in documents:
                documents[path] = Document(path.read_text(encoding="utf-8-sig"))
            scope = documents[path].anchor(location["anchor"])
            for criterion in specs[(entry["familyId"], entry["blockId"])]["minimum"]:
                # 只预填当前HTML中的候选片段；观察和状态仍为空/未测，绝不自动通过。
                quote = (heading_text(scope) if criterion["kind"] == "heading" else scope.text(body=criterion["kind"] == "body"))[:180].strip()
                if quote:
                    entry["criteria"][criterion["id"]]["targets"] = [
                        {"anchor": location["anchor"], "quote": quote}]
    return result


def _safe_file(base, relative):
    """只接受当前报告/产物内普通文件，拒绝越界或链接替换。"""
    if (not isinstance(relative, str) or not relative or relative.startswith("/") or
            any(c in relative for c in ("\\", ":")) or
            any(p in ("", ".", "..") for p in relative.split("/"))):
        raise ValueError("review paths must be relative and remain inside their root")
    path = base / relative
    ensure_plain_path(path)
    if not path.is_file():
        raise ValueError(f"review file missing: {relative}")
    return path


def review_errors(root, artifact, plan, coverage, report, checks):
    """每项最低要求都必须有本区真实内容和观察，图文与交互另核实画面。"""
    coverage_files = {e["path"] for c in checks if c["id"] == "page-coverage" for e in c["evidence"]}
    if "block-review.json" not in coverage_files:
        raise ValueError("page-coverage requires bound block-review.json evidence")
    review_path = _safe_file(report.parent, "block-review.json")
    # 复用严格JSON解析，防止重复字段覆盖。
    from site_quality import _object
    value = json.loads(review_path.read_text(encoding="utf-8-sig"), object_pairs_hook=_object)
    fields(value, ("schemaVersion", "reviewer", "method", "recordedAt", "entries"), "block review")
    version(value["schemaVersion"], "block review")
    for name in ("reviewer", "recordedAt"):
        text(value[name], name)
    if value["method"] not in ("browser", "user-manual", "mixed"):
        raise ValueError("block review requires actual browser or user-manual observations")
    visual_files = {e["path"] for c in checks if c["id"] == "visual-design" for e in c["evidence"]}
    expected = {(e["familyId"], e["blockId"], e["language"]): e for e in coverage}
    specs = specs_for(root, plan)
    documents, seen = {}, set()
    if not isinstance(value["entries"], list):
        raise ValueError("block review entries must be a list")
    for entry in value["entries"]:
        fields(entry, ("familyId", "blockId", "language", "status", "criteria", "layout", "planDeviation"), "block review entry")
        key = (entry["familyId"], entry["blockId"], entry["language"])
        if key not in expected or key in seen:
            raise ValueError("block review entries must uniquely match blockCoverage")
        seen.add(key)
        label = "/".join(key)
        if entry["status"] != "passed":
            raise ValueError(f"block review not passed: {label}")
        location = expected[key]
        path = _safe_file(artifact, location["path"])
        if path not in documents:
            documents[path] = Document(path.read_text(encoding="utf-8-sig"))
        document = documents[path]
        scope = document.anchor(location["anchor"])
        spec = specs[key[:2]]
        fields(entry["criteria"], [c["id"] for c in spec["minimum"]], "minimum content criteria")
        for criterion in spec["minimum"]:
            evidence = entry["criteria"][criterion["id"]]
            fields(evidence, ("targets", "observation"), "criterion evidence")
            text(evidence["observation"], "actual minimum content observation")
            targets = evidence["targets"]
            if not isinstance(targets, list) or not targets:
                raise ValueError(f"minimum criterion requires actual targets: {label}/{criterion['id']}")
            for target in targets:
                fields(target, ("anchor", "quote"), "criterion target")
                node = document.anchor(text(target["anchor"], "target anchor"))
                if not node.within(scope) or node.hidden():
                    raise ValueError("criterion target must be inside its visible block")
                kind = criterion["kind"]
                actual = heading_text(node) if kind == "heading" else node.text(body=kind == "body")
                quote = normalize(text(target["quote"], "actual excerpt"))
                if kind == "body" and not actual:
                    raise ValueError(f"heading/link-only block cannot satisfy body: {label}")
                if quote not in actual:
                    raise ValueError(f"excerpt must occur in actual {kind} content: {label}")
                if kind == "media" and not has_media(node, path, artifact):
                    raise ValueError(f"actual informative media required: {label}")
                if kind == "control" and not has_control(node):
                    raise ValueError(f"actual control required: {label}")
        fields(entry["layout"], ("desktop", "mobile"), "layout review")
        for view in ("desktop", "mobile"):
            observation = entry["layout"][view]
            fields(observation, ("evidence", "viewport", "observation"), "layout observation")
            if observation["evidence"] not in visual_files:
                raise ValueError("desktop/mobile evidence must belong to bound visual-design evidence")
            _safe_file(report.parent, observation["evidence"])
            text(observation["viewport"], "actual viewport")
            text(observation["observation"], "actual layout observation")
        text(entry["planDeviation"], "plan comparison: unchanged or actual adjustment and reason")
    if seen != set(expected):
        raise ValueError("block review must cover all blocks and languages")


def draft_report(root, report_id, origin):
    """复用站点审计的路径和摘要算法，只预填可验证的输入，所有检查仍待实测。"""
    from audit_site import audit, _candidate_inputs, _read_json, parse_runtime, sha256_artifact, sha256_source
    from local_acceptance import LOCAL_CHECKS, REPORT_ID, _Anchors, _preview_origin

    if not REPORT_ID.fullmatch(report_id):
        raise ValueError("invalid report ID")
    origin = _preview_origin(origin)
    result = audit(root, "implemented")
    if result["status"] != "passed":
        raise ValueError(result["checks"][-1]["observation"])
    profile = _read_json(root / ".harness/site-profile.json")
    runtime = parse_runtime((root / "docs/site/runtime.md").read_text(encoding="utf-8-sig"), profile["method"])
    output = runtime["artifactPath"]
    index = _safe_file(root, output + "/index.html")
    plan = marker((root / "docs/site/structure.md").read_text(encoding="utf-8"), "harness-page-blocks:v1")
    report = _read_json(root / "templates/local-acceptance.json")
    report.update(reportId=report_id, previewOrigin=origin, status="not-run", pages=[], blockCoverage=[],
                  inputs=_candidate_inputs(root)[0], source={"commit": None, "sha256": sha256_source(root, output)},
                  artifact={"path": output, "sha256": sha256_artifact(index.parent)})
    checks = sorted(LOCAL_CHECKS) + (["multilingual"] if profile["multilingual"] else [])
    report["checks"] = [{"id": key, "status": "not-run", "environment": "", "observation": "", "evidence": []}
                        for key in checks]
    anchors = _Anchors()
    anchors.feed(index.read_text(encoding="utf-8-sig"))
    for family, spec in plan["families"].items():
        for language in profile["languages"]:
            # 只推导单语言首页的同名唯一锚点，其他栏目和译文必须由实际产物定位。
            home = family == "home" and not profile["multilingual"]
            page = {"familyId": family, "language": language, "path": "index.html" if home else None, "anchor": None}
            report["pages"].append(page)
            for block in spec["blocks"]:
                key = block["id"]
                report["blockCoverage"].append({**page, "blockId": key,
                                                "anchor": key if home and anchors.anchors[key] == 1 else None})
    return report


def main():
    """输出草稿到标准输出，由调用者保存为新文件，绝不覆盖已有实测证据。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--draft", metavar="REPORT_ID", help="prepare an unverified local report after building")
    mode.add_argument("--scaffold", type=Path, help="local manifest with actual blockCoverage")
    parser.add_argument("--preview-origin", help="exact local origin, required with --draft")
    args = parser.parse_args()
    try:
        ensure_plain_path(args.root.absolute())
        if args.draft is not None:
            value = draft_report(args.root, args.draft, args.preview_origin)
        else:
            if args.preview_origin:
                parser.error("--preview-origin requires --draft")
            ensure_plain_path(args.scaffold.absolute())
            report = json.loads(args.scaffold.read_text(encoding="utf-8-sig"))
            output = report["artifact"]["path"]
            coverage = report["blockCoverage"]
            if output not in ("dist", "public") or not coverage:
                parser.error("先构建站点，用 --draft <报告 ID> --preview-origin <本地地址> 生成报告草稿，再核对 artifact.path 和 blockCoverage")
            for item in coverage:
                if not item["path"] or not item["anchor"]:
                    parser.error(f"请核对 blockCoverage 中的实际 HTML 和锚点：{item['familyId']}/{item['blockId']}/{item['language']}")
            plan = marker((args.root / "docs/site/structure.md").read_text(encoding="utf-8"), "harness-page-blocks:v1")
            artifact = _safe_file(args.root, output + "/index.html").parent
            value = scaffold(args.root, plan, coverage, artifact)
        print(json.dumps(value, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
