"""按用户点名的内容与用途核对模拟保留例外；摘要不能证明用户授权真实。"""
from __future__ import annotations

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path
import re

from harness_files import ensure_plain_path
from site_quality import demo_registry, fields, marker, text, version

MARKER = "harness-content-exceptions:v1"
USES = {"content-acceptance", "publication"}


def snapshot(root: Path, entry: dict) -> dict:
    """绑定条目及实际正文源；同一文件的授权记录不参与自身摘要。"""
    sources = []
    for relative in entry["sourcePaths"]:
        path = root / relative
        ensure_plain_path(path)
        if not path.is_file():
            raise ValueError(f"exception source must exist: {relative}")
        raw = path.read_bytes()
        if relative == "docs/site/content.md":
            body = re.sub(r"<!--\s*" + MARKER + r"\s*\{.*?\}\s*-->", "",
                          raw.decode("utf-8"), flags=re.S).strip()
            raw = body.encode("utf-8")
        sources.append({"path": relative, "sha256": hashlib.sha256(raw).hexdigest()})
    encoded = json.dumps(entry, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"itemSha256": hashlib.sha256(encoded).hexdigest(), "sourceFiles": sources}


def approved(root: Path, document: str, registry: dict, purpose: str) -> set[str]:
    """只放行当前用途、当前内容的有效例外；撤回、越界与过期均不放行。"""
    if purpose not in USES:
        raise ValueError("unsupported content exception purpose")
    data = marker(document, MARKER, optional=True)
    if data is None:
        return set()
    fields(data, ("schemaVersion", "items"), "content exceptions")
    version(data["schemaVersion"], "content exceptions")
    if not isinstance(data["items"], list):
        raise ValueError("content exception items must be a list")
    by_id = {item["id"]: item for item in registry["items"]}
    seen, active, allowed = set(), set(), set()
    for item in data["items"]:
        fields(item, ("id", "demoId", "status", "uses", "userInstruction",
                      "instructionSource", "confirmedOn", "snapshot"), "content exception")
        key = text(item["id"], "exception id")
        if key in seen:
            raise ValueError("duplicate content exception id")
        seen.add(key)
        text(item["demoId"], "exception demoId")
        if item["status"] not in ("active", "revoked"):
            raise ValueError("exception status must be active or revoked")
        uses = item["uses"]
        if (not isinstance(uses, list) or not uses or
                any(not isinstance(use, str) or use not in USES for use in uses) or
                len(set(uses)) != len(uses)):
            raise ValueError("exception uses must name supported unique purposes")
        for name in ("userInstruction", "instructionSource", "confirmedOn"):
            text(item[name], "exception " + name)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["confirmedOn"]):
            raise ValueError("exception confirmedOn requires ISO date")
        date.fromisoformat(item["confirmedOn"])
        fields(item["snapshot"], ("itemSha256", "sourceFiles"), "exception snapshot")
        if item["status"] == "revoked":
            continue
        demo_id = item["demoId"]
        if demo_id not in by_id or by_id[demo_id]["status"] != "simulated":
            raise ValueError("active exception must reference a simulated item")
        if demo_id in active:
            raise ValueError("only one active exception per simulated item")
        active.add(demo_id)
        if item["snapshot"] != snapshot(root, by_id[demo_id]):
            raise ValueError("content exception is stale: " + demo_id)
        # 发布还需内容验收范围；只批准审稿并不授权把模拟内容带到公开站。
        required = {purpose, "content-acceptance"}
        if required <= set(uses):
            allowed.add(demo_id)
    return allowed


def main() -> int:
    """只输出指定条目的内容快照，不创建许可，不默认授权任何用途。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--snapshot", required=True, help="existing demo item ID")
    args = parser.parse_args()
    try:
        root = args.project_root.absolute()
        path = root / "docs/site/content.md"
        ensure_plain_path(path)
        doc = path.read_text(encoding="utf-8")
        readiness = marker(doc, "harness-content-readiness:v1")
        registry = demo_registry(root, doc, readiness, required=True)
        entry = next((e for e in registry["items"] if e["id"] == args.snapshot), None)
        if entry is None or entry["status"] != "simulated":
            raise ValueError("snapshot requires an existing simulated item")
        print(json.dumps(snapshot(root, entry), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
