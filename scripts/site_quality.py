"""核对页面区块计划、用户视觉输入及本地模拟内容；不代替实际视觉审阅。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from harness_files import ensure_plain_path

def _object(pairs):
    """拒绝重复键，避免后写值掩盖原始决定。"""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate quality field: {key}")
        result[key] = value
    return result

def marker(text: str, name: str, *, optional=False):
    """只读取唯一机器块；未填写模板不能作为项目事实。"""
    matches = re.findall(r"<!--\s*" + re.escape(name) + r"\s*(\{.*?\})\s*-->", text, re.S)
    if optional and not matches:
        return None
    if len(matches) != 1:
        raise ValueError(f"exactly one {name} marker required")
    return json.loads(matches[0], object_pairs_hook=_object)

def fields(value, names, label):
    """精确字段避免未识别配置被静默忽略。"""
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{label} requires exact fields: {', '.join(names)}")
    return value

def text(value, label):
    """拒绝空记录；非空本身不证明事实正确。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty")
    return value.strip()

def version(value, label):
    """版本字段不能以布尔或浮点数冒充整数。"""
    if type(value) is not int or value != 1:
        raise ValueError(f"{label} requires schemaVersion 1")

def catalog(root: Path):
    """读取随初始化复制的唯一类型与区块目录。"""
    path = root / "contracts/page-blueprints.json"
    ensure_plain_path(path)
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_object)
    quality_path = root / "contracts/block-quality.json"
    ensure_plain_path(quality_path)
    quality = json.loads(quality_path.read_text(encoding="utf-8"), object_pairs_hook=_object)
    fields(quality, ("schemaVersion", "families", "homes"), "block quality catalog")
    version(quality["schemaVersion"], "block quality catalog")
    expected = {"families": {k: v["blocks"] for k, v in data["families"].items() if k != "home"},
                "homes": {k: v["home"] for k, v in data["types"].items()}}
    for group, families in expected.items():
        fields(quality[group], families, group)
        for family, blocks in families.items():
            fields(quality[group][family], [b["id"] for b in blocks], "quality blocks")
            for b in blocks:
                rule = quality[group][family][b["id"]]
                fields(rule, ("minimum", "layoutRule"), "block quality")
                text(rule["layoutRule"], "layout rule")
                if not isinstance(rule["minimum"], list) or not rule["minimum"]:
                    raise ValueError("block quality requires minimum criteria")
                seen = set()
                for criterion in rule["minimum"]:
                    fields(criterion, ("id", "kind", "requirement"), "minimum criterion")
                    key = text(criterion["id"], "criterion id")
                    if key in seen or criterion["kind"] not in ("body", "media", "control", "heading"):
                        raise ValueError("invalid or duplicate minimum criterion")
                    seen.add(key)
                    text(criterion["requirement"], "criterion requirement")
    data["quality"] = quality
    return data

def blueprint(data, site_type, family):
    """首页有五类独立结构，其余栏目叠加同类网站的阅读重点。"""
    entry = data["families"][family]
    site = data["types"][site_type]
    blocks = site["home"] if family == "home" else entry["blocks"]
    overrides = site.get("overrides", {}).get(family, {})
    merged = [{**b, **overrides.get(b["id"], {})} for b in blocks]
    rules = data["quality"]["homes"][site_type] if family == "home" else data["quality"]["families"][family]
    for block in merged:
        rule = rules[block["id"]]
        block["minimum"] = [{**item, "requirement": block["display"] if item["requirement"] == "$display"
                             else item["requirement"]} for item in rule["minimum"]]
        block["layoutRule"] = block["layout"] if rule["layoutRule"] == "$layout" else rule["layoutRule"]
    return {
        **entry,
        "focus": data["types"][site_type]["focus"][family],
        "blocks": merged,
    }

def page_plan(root: Path, document: str, profile: dict, families: dict):
    """必备区块不可静默删减；顺序可调，条件区块必须明确适用性。"""
    value = marker(document, "harness-page-blocks:v1")
    fields(value, ("schemaVersion", "siteType", "families"), "page blocks")
    version(value["schemaVersion"], "page blocks")
    if value["siteType"] != profile["siteType"]:
        raise ValueError("page blocks siteType must match profile")
    selected = {key for key, mode in families["families"].items() if mode != "omit"}
    if not isinstance(value["families"], dict) or set(value["families"]) != selected:
        raise ValueError("page blocks must cover exactly the selected families")
    data = catalog(root)
    for family, plan in value["families"].items():
        fields(plan, ("focus", "conditions", "blocks"), "family plan")
        text(plan["focus"], "type-specific focus")
        specs = blueprint(data, profile["siteType"], family)["blocks"]
        conditional = {b["id"] for b in specs if b["requirement"] == "conditional"}
        conditions = plan["conditions"]
        if not isinstance(conditions, dict) or set(conditions) != conditional:
            raise ValueError(f"{family}: decide all conditional blocks")
        enabled = set()
        for key, decision in conditions.items():
            fields(decision, ("enabled", "reason"), "condition")
            if type(decision["enabled"]) is not bool:
                raise ValueError("condition enabled must be boolean")
            text(decision["reason"], "condition reason")
            if decision["enabled"]:
                enabled.add(key)
        # 可由已选栏目确定的首页条件不得凭空判为不适用。
        if family == "home":
            triggered = set()
            if profile["siteType"] == "marketing" and selected & {"articles", "news", "help-center"}:
                triggered.add("resources")
            if profile["siteType"] == "corporate" and "news" in selected:
                triggered.add("news")
            if not triggered <= enabled:
                raise ValueError("selected columns require the corresponding home resource/news block")
        required = {b["id"] for b in specs if b["requirement"] == "required" or
                    (b["requirement"] == "complete" and families["families"][family] == "complete")} | enabled
        allowed = {b["id"] for b in specs if b["id"] not in conditional or b["id"] in enabled}
        if not isinstance(plan["blocks"], list) or not plan["blocks"]:
            raise ValueError(f"{family}: blocks must be nonempty")
        ids = set()
        for block in plan["blocks"]:
            fields(block, ("id", "content", "layout", "media", "mobile"), "planned block")
            key = block["id"]
            if not isinstance(key, str) or key not in allowed or key in ids:
                raise ValueError(f"{family}: unknown, inactive or duplicate block")
            ids.add(key)
            for field in ("content", "layout", "media", "mobile"):
                text(block[field], f"{family}/{key}/{field}")
        if required - ids:
            raise ValueError(f"{family}: missing required blocks: {', '.join(sorted(required - ids))}")
    return value

def visual_intent(document: str):
    """关键词由用户提供或选定；直接出稿模式不能跳过输入收集。"""
    value = marker(document, "harness-visual-intent:v1")
    fields(value, ("schemaVersion", "keywords", "selectionSource", "brand", "mode"), "visual intent")
    version(value["schemaVersion"], "visual intent")
    if value["mode"] not in ("choose-first", "draft-first"):
        raise ValueError("visual mode must be selected")
    text(value["selectionSource"], "actual user keyword selection source")
    fields(value["brand"], ("status", "input", "decision"), "brand")
    if value["brand"]["status"] not in ("provided", "none", "delegated", "asked-unprovided"):
        raise ValueError("brand color must be collected or explicitly delegated")
    for key in ("input", "decision"):
        text(value["brand"][key], f"brand {key}")
    if not isinstance(value["keywords"], list) or len(value["keywords"]) < 4:
        raise ValueError("at least four selected visual keywords required")
    seen = set()
    for item in value["keywords"]:
        fields(item, ("term", "dimension", "application"), "visual keyword")
        term = text(item["term"], "keyword").casefold()
        if term in seen:
            raise ValueError("visual keywords must be distinct")
        seen.add(term)
        if item["dimension"] not in ("style", "layout", "color", "graphics", "emotion", "avoid"):
            raise ValueError("unknown visual keyword dimension")
        text(item["application"], "keyword implementation meaning")
    return value

def demo_registry(root: Path, document: str, readiness: dict, *, required=False):
    """模拟条目只豁免真实材料替换事项，不允许豁免未测视觉或一般缺陷。"""
    value = marker(document, "harness-demo-content:v1", optional=not required)
    if value is None:
        return {"schemaVersion": 1, "items": []}
    fields(value, ("schemaVersion", "items"), "demo registry")
    version(value["schemaVersion"], "demo registry")
    if not isinstance(value["items"], list):
        raise ValueError("demo items must be a list")
    readiness_ids = {i["id"] for name in ("followUpQuestions", "mustChange") for i in readiness[name]}
    seen, mapped = set(), set()
    kinds = {"copy", "article", "case", "partner", "identity", "pricing", "download", "release",
             "policy", "contact", "interface", "media", "job", "help"}
    for entry in value["items"]:
        fields(entry, ("id", "kind", "status", "readinessIds", "sourcePaths", "artifactPaths",
                       "values", "replacement"), "demo item")
        key = text(entry["id"], "demo id")
        if key in seen:
            raise ValueError("demo ids must be unique")
        seen.add(key)
        if entry["kind"] not in kinds or entry["status"] not in ("simulated", "replaced", "removed"):
            raise ValueError("unsupported demo kind or status")
        for name in ("readinessIds", "sourcePaths", "artifactPaths", "values"):
            if not isinstance(entry[name], list) or any(not isinstance(v, str) or not v.strip() for v in entry[name]):
                raise ValueError(f"demo {name} must be a string list")
            if len(set(entry[name])) != len(entry[name]):
                raise ValueError(f"demo {name} must be unique")
        ids = set(entry["readinessIds"])
        if not ids or not ids <= readiness_ids or ids & mapped:
            raise ValueError("demo item requires unique linked follow-up/mustChange IDs")
        mapped |= ids
        if not entry["sourcePaths"] or not entry["artifactPaths"]:
            raise ValueError("demo item requires source and artifact paths")
        for path in entry["sourcePaths"] + entry["artifactPaths"]:
            if "\\" in path or ":" in path or path.startswith("/") or any(p in ("", ".", "..") for p in path.split("/")):
                raise ValueError("demo paths must be project/artifact relative without wildcards")
            if any(c in path for c in "*?[]"):
                raise ValueError("demo paths must not contain wildcards")
        # 源路径在内容规划期可尚未创建，验收期另核对。
        text(entry["replacement"], "demo replacement instructions")
    return value

def content_gate(root: Path, document: str, readiness: dict, mode: str, *, purpose="content-acceptance"):
    """正式模式默认拒绝模拟内容；仅按明确用途与当前字节放行点名例外。"""
    from content_exceptions import approved
    registry = demo_registry(root, document, readiness, required=mode == "demo")
    simulated = [e for e in registry["items"] if e["status"] == "simulated"]
    approved_ids = approved(root, document, registry, purpose)
    if mode != "demo" and any(e["id"] not in approved_ids for e in simulated):
        raise ValueError("formal content still contains registered simulated items without an applicable explicit exception")
    allowed_entries = simulated if mode == "demo" else [e for e in simulated if e["id"] in approved_ids]
    allowed_ids = {i for e in allowed_entries for i in e["readinessIds"]}
    opened = [i["id"] for name in ("followUpQuestions", "mustChange", "previewAdjustments")
              for i in readiness[name] if i["status"] == "open" and
              (name == "previewAdjustments" or i["id"] not in allowed_ids)]
    if opened:
        raise ValueError("local content readiness contains open items: " + ", ".join(opened))
    contacts = {}
    for entry in simulated:
        for source in entry["sourcePaths"]:
            path = root / source
            ensure_plain_path(path)
            if not path.is_file():
                raise ValueError(f"demo source must exist: {source}")
        if entry["kind"] == "contact":
            for value in entry["values"]:
                if not re.fullmatch(r"[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.invalid", value):
                    raise ValueError("demo contact exceptions only allow exact .invalid email text")
            for path in entry["artifactPaths"]:
                contacts.setdefault(path, set()).update(entry["values"])
    return registry, contacts

def main():
    """按需读取一个类型/栏目规范，避免每次加载全库或生成具体品牌网站。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--type")
    parser.add_argument("--family")
    parser.add_argument("--check-visual", type=Path, help="validate the actual visual brief before producing designs")
    args = parser.parse_args()
    if args.check_visual is not None:
        if args.type or args.family:
            parser.error("--check-visual cannot be combined with type/family")
        ensure_plain_path(args.check_visual.absolute())
        visual_intent(args.check_visual.read_text(encoding="utf-8"))
        print("Visual input structure validated; user source and visual quality still require review.")
        return
    if not args.type or not args.family:
        parser.error("provide --type and --family, or --check-visual")
    root = Path(__file__).resolve().parents[1]
    data = catalog(root)
    if args.type not in data["types"] or args.family not in data["families"]:
        parser.error("unknown site type or family")
    print(json.dumps(blueprint(data, args.type, args.family), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
