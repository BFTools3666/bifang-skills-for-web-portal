"""为真实构建准备空产物目录，保留旧字节且不执行构建或部署。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

from audit_site import parse_runtime, sha256_artifact
from harness_files import ensure_plain_path
from site_profile import normalize_profile
from validate_harness import validate


def _artifact_state(path: Path) -> dict:
    """绑定现有输出；空目录和不存在也要区分，拒绝特殊文件和链接。"""
    ensure_plain_path(path)
    if not path.exists():
        return {"exists": False, "files": 0, "sha256": None}
    if not path.is_dir():
        raise ValueError("artifact path must be a directory")
    files = 0
    for item in path.rglob("*"):
        ensure_plain_path(item)
        if item.is_file():
            files += 1
        elif not item.is_dir():
            raise ValueError(f"special artifact entry is not allowed: {item}")
    return {"exists": True, "files": files,
            "sha256": sha256_artifact(path) if files else None}


def prepare(root: Path, build_id: str, apply: bool = False) -> dict:
    """只允许下游固定输出目录，旧目录移动到本次独占备份后再创建空目录。"""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", build_id):
        raise ValueError("build-id must be 1..64 lowercase ASCII letters, digits or hyphens")
    ensure_plain_path(root.absolute())
    root = root.resolve()
    errors = validate(root)
    if errors:
        raise ValueError("; ".join(errors))
    metadata = json.loads((root / "harness.json").read_text(encoding="utf-8"))
    if metadata["kind"] != "project":
        raise ValueError("build preparation requires a downstream project")
    profile_path = root / ".harness/site-profile.json"
    runtime_path = root / "docs/site/runtime.md"
    ensure_plain_path(runtime_path)
    profile_bytes = profile_path.read_bytes()
    runtime_bytes = runtime_path.read_bytes()
    profile = normalize_profile(json.loads(profile_bytes))
    if profile["status"] != "configured":
        raise ValueError("build preparation requires a configured profile")
    runtime = parse_runtime(runtime_bytes.decode("utf-8-sig"), profile["method"])
    artifact = root / runtime["artifactPath"]
    archive = root / "release/build-backups" / build_id
    ensure_plain_path(archive)
    if archive.exists():
        raise ValueError(f"build-id already exists; use a new build-id: {archive}")
    old = _artifact_state(artifact)
    saved = archive / runtime["artifactPath"]
    result = {
        "status": "preview", "buildId": build_id,
        "artifactPath": str(artifact), "backupPath": str(saved) if old["exists"] else None,
        "previousArtifact": old, "buildExecuted": False,
        "note": "Stop any process writing the output first. This is not a build or production baseline.",
    }
    if not apply:
        return result
    # 写前复读固定事实和输出，不让预览后换方法或并发构建被静默接管。
    if (profile_path.read_bytes() != profile_bytes or runtime_path.read_bytes() != runtime_bytes
            or _artifact_state(artifact) != old):
        raise ValueError("build inputs or artifact changed during preparation")
    ensure_plain_path(archive)
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.mkdir()
    if old["exists"]:
        ensure_plain_path(artifact)
        artifact.rename(saved)
        if _artifact_state(saved) != old:
            raise ValueError(f"artifact changed while moving; retained at {saved}; do not build")
    # 不递归删除，也不覆盖异常期间出现的新目录；失败时原字节仍在明确备份路径。
    try:
        artifact.mkdir()
    except OSError as exc:
        raise ValueError(f"cannot create empty artifact directory; backup retained at {saved}: {exc}") from exc
    result["status"] = "prepared"
    (archive / "preparation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    return result


def main() -> int:
    """默认只读预览；显式 apply 才移动旧产物，输出始终不宣称构建通过。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--build-id", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.root, args.build_id, args.apply), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
