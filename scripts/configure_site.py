"""在已有终端项目中预览或保存完整站点配置，不生成页面或覆盖内容。"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from harness_files import ensure_plain_path
from site_profile import normalize_profile
from validate_harness import validate


def configure(root: Path, proposed: dict, apply: bool) -> dict:
    """校验项目与配置后仅原子替换 profile，写入前核对原字节避免覆盖并发改动。"""
    ensure_plain_path(root.absolute())
    root = root.resolve()
    errors = validate(root, replaceable_fact=".harness/site-profile.json")
    if errors:
        raise ValueError("invalid project: " + "; ".join(errors))
    metadata = json.loads((root / "harness.json").read_text(encoding="utf-8"))
    if metadata["kind"] != "project":
        raise ValueError("configure is only available in a downstream project")
    target = root / ".harness/site-profile.json"
    ensure_plain_path(target)
    original = target.read_bytes()
    before = json.loads(original)
    if isinstance(proposed, dict) and "siteType" not in proposed:
        proposed = dict(proposed, siteType=before["siteType"])
    profile = normalize_profile(proposed)
    if profile["status"] != "configured":
        raise ValueError("configure requires a complete configured profile")
    changes = {key: {"before": before.get(key), "after": value}
               for key, value in profile.items() if before.get(key) != value}
    if apply and changes:
        temporary = None
        try:
            ensure_plain_path(target)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                             dir=target.parent, prefix="profile-", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(profile, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            ensure_plain_path(target)
            if target.read_bytes() != original:
                raise ValueError("profile changed during configuration; refusing overwrite")
            os.replace(temporary, target)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return {"status": "configured" if apply else "preview", "changes": changes,
            "siteProfile": profile,
            "contentTemplate": str(root / "templates/content-structures" / (profile["templateId"] + ".md")),
            "websiteRuntime": "not-tested", "content": "not-written"}


def main() -> int:
    """解析本地 JSON 并报告配置结果，不调用外部服务或部署。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        ensure_plain_path(args.profile.absolute())
        proposed = json.loads(args.profile.read_text(encoding="utf-8-sig"))
        print(json.dumps(configure(args.project_root, proposed, args.apply), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
