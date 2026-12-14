"""在下游项目中预览或保存分析配置，不向页面注入脚本或发送事件。"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile

from analytics_config import normalize_analytics
from harness_files import ensure_plain_path
from validate_harness import validate


def configure(root: Path, proposed: dict, apply: bool) -> dict:
    """只原子更新项目分析事实，运行时接入仍由实际建站阶段完成。"""
    ensure_plain_path(root.absolute())
    root = root.resolve()
    errors = validate(root, replaceable_fact=".harness/analytics.json")
    if errors:
        raise ValueError("invalid project: " + "; ".join(errors))
    metadata = json.loads((root / "harness.json").read_text(encoding="utf-8"))
    if metadata["kind"] != "project":
        raise ValueError("analytics configuration is only available in a downstream project")
    configuration = normalize_analytics(proposed)
    target = root / ".harness/analytics.json"
    ensure_plain_path(target)
    original = target.read_bytes() if target.exists() else None
    if original is None:
        before = None
        prior_state = "missing"
    else:
        try:
            before = json.loads(original)
            prior_state = "present"
        except (UnicodeDecodeError, json.JSONDecodeError):
            before = None
            prior_state = "invalid"
    changes = ({"configuration": {"before": prior_state, "after": configuration}}
               if not isinstance(before, dict) else
               {key: {"before": before.get(key), "after": value}
                for key, value in configuration.items() if before.get(key) != value})
    if apply and changes:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                             dir=target.parent, prefix="analytics-", suffix=".tmp",
                                             delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(configuration, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            ensure_plain_path(target)
            if original is None:
                if target.exists():
                    raise ValueError("analytics configuration appeared during update; refusing overwrite")
                try:
                    os.link(temporary, target)
                except FileExistsError as exc:
                    raise ValueError("analytics configuration appeared during update; refusing overwrite") from exc
            else:
                if not target.exists() or target.read_bytes() != original:
                    raise ValueError("analytics configuration changed during update; refusing overwrite")
                os.replace(temporary, target)
                temporary = None
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()
    return {"status": "configured" if apply else "preview", "changes": changes,
            "analyticsConfig": configuration,
            "requestedEnabled": configuration["enabled"], "runtimeModified": False,
            "runtimeIntegration": "not-checked", "eventsSentByCommand": False,
            "providerDelivery": "not-checked"}


def main() -> int:
    """解析本地 JSON 并返回结构化结果，不加载第三方脚本。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        ensure_plain_path(args.config.absolute())
        proposed = json.loads(args.config.read_text(encoding="utf-8-sig"))
        print(json.dumps(configure(args.project_root, proposed, args.apply), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
