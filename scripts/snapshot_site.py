"""保存可离线复核的本地基线；不执行验收、部署、外部秘密备份或永久 WORM 封存。"""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile

from audit_site import (_https_origin, _posix_parts, _read_json, parse_runtime,
                        sha256_artifact, sha256_source)
from harness_files import ensure_plain_path
from site_profile import normalize_profile


ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TRANSIENT_ROOTS = {".git", "release", "node_modules", ".venv", "test-results", "playwright-report"}
LIMITATION = "Byte-integrity snapshot only; not acceptance, deployment verification, secret backup or permanent WORM."


def _identifier(value: str) -> str:
    """限制标识为短 ASCII 路径片段，拒绝 Windows 设备名。"""
    devices = {"CON", "PRN", "AUX", "NUL", *[f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10)]}
    if (not isinstance(value, str) or len(value) > 64 or not ID.fullmatch(value)
            or value.upper() in devices):
        raise ValueError("ID must be a non-reserved ASCII kebab-case identifier of at most 64 characters")
    return value


def _root(path: Path) -> Path:
    """只接受真实独立下游根，不需要 Git，也不把源模板当作网站。"""
    ensure_plain_path(path.absolute())
    root = path.resolve(strict=True)
    metadata = _read_json(root / "harness.json")
    if not isinstance(metadata, dict) or metadata.get("kind") != "project" or metadata.get("initialized") is not True:
        raise ValueError("snapshot creation requires an initialized downstream project")
    for parent in root.parents:
        if (parent / "harness.json").exists():
            raise ValueError("downstream root must not be nested in another Harness project")
    return root


def _runtime(root: Path) -> dict:
    """复用现有 profile/runtime 契约，不额外声称网站通过候选检查。"""
    profile = normalize_profile(_read_json(root / ".harness/site-profile.json"))
    if profile["status"] != "configured":
        raise ValueError("snapshot requires a configured profile and existing runtime")
    path = root / "docs/site/runtime.md"
    ensure_plain_path(path)
    return parse_runtime(path.read_text(encoding="utf-8-sig"), profile["method"])


def _inventory(root: Path, artifact: str | None = None) -> dict[str, str]:
    """枚举普通文件；source 排除范围镜像 sha256_source，再用原函数交叉复算。"""
    ensure_plain_path(root)
    if not root.is_dir():
        raise ValueError(f"missing directory: {root}")
    files: dict[str, str] = {}
    def fail(error: OSError) -> None:
        """不可读目录不得静默漏掉。"""
        raise error
    for current, directories, names in os.walk(root, followlinks=False, onerror=fail):
        base = Path(current)
        for name in list(directories):
            path = base / name
            if artifact is not None and (name == "__pycache__" or
                    (base == root and name in TRANSIENT_ROOTS | {artifact})):
                directories.remove(name)
                continue
            ensure_plain_path(path)
        for name in names:
            path = base / name
            if artifact is not None and (name == "__pycache__" or path.suffix == ".pyc" or
                    (base == root and name in TRANSIENT_ROOTS | {artifact})):
                continue
            ensure_plain_path(path)
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError(f"not a regular file: {path}")
            files[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    if not files:
        raise ValueError(f"snapshot inventory must contain at least one file: {root}")
    return dict(sorted(files.items()))


def _reject_secret_files(root: Path, files: dict[str, str]) -> None:
    """拒绝常见秘密文件而不改变源码摘要范围；其余秘密仍由项目保管规则约束。"""
    for relative in files:
        path = Path(relative)
        name = path.name.lower()
        env = (name == ".env" or name.startswith(".env.")) and name not in {".env.example", ".env.sample"}
        private = path.suffix.lower() in {".pem", ".key", ".p12", ".pfx"} or name in {
            "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials", "credentials.json",
        }
        if name in {".env.example", ".env.sample"}:
            text = root.joinpath(*_posix_parts(relative)).read_text(encoding="utf-8-sig")
            for line in text.splitlines():
                key, separator, value = line.partition("=")
                sensitive = re.search(r"secret|token|password|private|credential|api.?key|access.?key", key, re.I)
                placeholder = re.search(r"replace|your[-_ ]|example|sample|change.?me|todo|\$\{|\{\{", value, re.I)
                if separator and not key.lstrip().startswith("#") and sensitive and value.strip(" '\"") and not placeholder:
                    private = True
            private = private or bool(re.search(r"-----BEGIN .*PRIVATE KEY-----", text))
        if env or private:
            raise ValueError(f"potential secret file must move to safe external configuration before snapshot: {relative}")


def _digest(files: dict[str, str]) -> str:
    """使用阶段审计的路径、NUL、文件摘要、NUL 编码计算目录身份。"""
    digest = hashlib.sha256()
    for relative, value in sorted(files.items()):
        digest.update(relative.encode("utf-8") + b"\0" + bytes.fromhex(value) + b"\0")
    return digest.hexdigest()


def _copy_files(source: Path, destination: Path, files: dict[str, str]) -> None:
    """只新增已盘点文件，并在复制时再次核对来源字节。"""
    destination.mkdir()
    for relative, expected in files.items():
        original = source.joinpath(*_posix_parts(relative))
        ensure_plain_path(original)
        content = original.read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"input changed while copying: {original}")
        target = destination.joinpath(*_posix_parts(relative))
        ensure_plain_path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content)
        shutil.copymode(original, target, follow_symlinks=False)


def _write_json(path: Path, value: dict) -> None:
    """排他创建 JSON，不覆盖已有快照或部署关联。"""
    ensure_plain_path(path)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def _rename_new(source: Path, target: Path) -> None:
    """同文件系统原子发布且不覆盖；Unix 使用原生 no-replace，未知平台失败关闭。"""
    ensure_plain_path(source)
    ensure_plain_path(target)
    if target.exists():
        raise FileExistsError(f"snapshot already exists: {target}")
    if os.name == "nt":
        os.rename(source, target)  # Windows rename 在目标存在时拒绝覆盖。
        return
    library = ctypes.CDLL(None, use_errno=True)
    if sys.platform.startswith("linux") and hasattr(library, "renameat2"):
        function = library.renameat2
        function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        result = function(-100, os.fsencode(source), -100, os.fsencode(target), 1)
    elif sys.platform == "darwin" and hasattr(library, "renamex_np"):
        function = library.renamex_np
        function.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        result = function(os.fsencode(source), os.fsencode(target), 4)
    else:
        raise ValueError("atomic no-replace rename is unavailable on this platform")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))


def _verify_at(path: Path, snapshot_id: str) -> dict:
    """只复核保存副本及清单；原网站可以已经修改或不再存在。"""
    ensure_plain_path(path)
    manifest_path = path / "manifest.json"
    ensure_plain_path(manifest_path)
    original = manifest_path.read_bytes()
    manifest = _read_json(manifest_path)
    expected = {"schemaVersion", "kind", "snapshotId", "createdAt", "projectRoot", "runtime", "source", "artifact", "evidence", "limitation"}
    if (not isinstance(manifest, dict) or set(manifest) != expected or
            type(manifest["schemaVersion"]) is not int or manifest["schemaVersion"] != 1 or
            manifest["kind"] != "website-baseline-snapshot" or manifest["snapshotId"] != snapshot_id or
            manifest["limitation"] != LIMITATION):
        raise ValueError("invalid snapshot manifest")
    if {item.name for item in path.iterdir()} != {"source", "artifact", "evidence", "manifest.json"}:
        raise ValueError("unexpected snapshot entries")
    runtime = _runtime(path / "source")
    if manifest["runtime"] != runtime:
        raise ValueError("snapshot runtime differs from saved source")
    inventories = {}
    for name in ("source", "artifact", "evidence"):
        section = manifest[name]
        if not isinstance(section, dict) or set(section) != {"originalPath", "sha256", "files"}:
            raise ValueError(f"invalid snapshot section: {name}")
        inventories[name] = _inventory(path / name)
        if section["files"] != inventories[name] or section["sha256"] != _digest(inventories[name]):
            raise ValueError(f"snapshot {name} bytes differ from manifest")
    evidence_parts = _posix_parts(manifest["evidence"]["originalPath"])
    if len(evidence_parts) != 2 or evidence_parts[0] != "release" or evidence_parts[1].casefold() in {"snapshots", "snapshot-deployments"}:
        raise ValueError("invalid snapshot evidence origin")
    if manifest["source"]["originalPath"] != "." or manifest["artifact"]["originalPath"] != runtime["artifactPath"]:
        raise ValueError("invalid snapshot source or artifact origin")
    if "index.html" not in inventories["artifact"]:
        raise ValueError("saved artifact has no root index.html")
    if sha256_source(path / "source", runtime["artifactPath"]) != manifest["source"]["sha256"]:
        raise ValueError("saved source does not match audit_site source scope")
    for name, files in inventories.items():
        if _inventory(path / name) != files:
            raise ValueError(f"snapshot {name} changed during verification")
    ensure_plain_path(manifest_path)
    if manifest_path.read_bytes() != original:
        raise ValueError("snapshot manifest changed during verification")
    return manifest


def create_snapshot(root: Path, snapshot_id: str, evidence_relative: str) -> dict:
    """固定部署前真实字节；尾复读变化即失败，不生成候选通过结论。"""
    snapshot_id = _identifier(snapshot_id)
    root = _root(root)
    runtime = _runtime(root)
    artifact_relative = runtime["artifactPath"]
    parts = _posix_parts(evidence_relative)
    if len(parts) != 2 or parts[0] != "release" or parts[1].casefold() in {"snapshots", "snapshot-deployments"}:
        raise ValueError("evidence must be one existing release/<id> directory, never snapshots")
    evidence = root.joinpath(*parts)
    paths = {"source": root, "artifact": root / artifact_relative, "evidence": evidence}
    inventories = {name: _inventory(path, artifact_relative if name == "source" else None)
                   for name, path in paths.items()}
    for name, files in inventories.items():
        _reject_secret_files(paths[name], files)
    if "index.html" not in inventories["artifact"]:
        raise ValueError("artifact requires an existing root index.html")
    if _digest(inventories["source"]) != sha256_source(root, artifact_relative):
        raise ValueError("source inventory changed or differs from audit_site source scope")
    if _digest(inventories["artifact"]) != sha256_artifact(paths["artifact"]):
        raise ValueError("artifact changed during inventory")
    parent = root / "release/snapshots"
    ensure_plain_path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / snapshot_id
    ensure_plain_path(target)
    if target.exists():
        raise FileExistsError(f"snapshot already exists: {target}")
    temporary = Path(tempfile.mkdtemp(prefix=f".{snapshot_id}-", dir=parent))
    try:
        for name, path in paths.items():
            _copy_files(path, temporary / name, inventories[name])
        manifest = {"schemaVersion": 1, "kind": "website-baseline-snapshot", "snapshotId": snapshot_id,
                    "createdAt": datetime.now(timezone.utc).isoformat(), "projectRoot": str(root),
                    "runtime": runtime, "limitation": LIMITATION}
        for name, original_path in (("source", "."), ("artifact", artifact_relative), ("evidence", evidence_relative)):
            manifest[name] = {"originalPath": original_path, "sha256": _digest(inventories[name]), "files": inventories[name]}
        _write_json(temporary / "manifest.json", manifest)
        _verify_at(temporary, snapshot_id)
        for name, path in paths.items():
            if _inventory(path, artifact_relative if name == "source" else None) != inventories[name]:
                raise ValueError(f"{name} changed during snapshot creation")
        if sha256_source(root, artifact_relative) != manifest["source"]["sha256"]:
            raise ValueError("source changed during snapshot creation")
        _rename_new(temporary, target)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ValueError(f"{exc}; incomplete private snapshot retained at {temporary}") from exc
    return {"status": "snapshot-created", "snapshot": str(target),
            "manifestSha256": hashlib.sha256((target / "manifest.json").read_bytes()).hexdigest(), "limitation": LIMITATION}


def verify_snapshot(path: Path) -> dict:
    """按显式快照目录离线复核，允许将快照移到另一台机器但保留目录 ID。"""
    ensure_plain_path(path.absolute())
    path = path.resolve(strict=True)
    manifest = _verify_at(path, _identifier(path.name))
    return {"status": "snapshot-verified", "snapshot": str(path), "snapshotId": manifest["snapshotId"],
            "manifestSha256": hashlib.sha256((path / "manifest.json").read_bytes()).hexdigest(), "limitation": LIMITATION}


def record_deployment(root: Path, snapshot_id: str, record_id: str, deployment_id: str, origin: str) -> dict:
    """排他写入调用者提供的部署关联，不改快照、不声称工具观察到了上线。"""
    root = _root(root)
    snapshot_id, record_id = _identifier(snapshot_id), _identifier(record_id)
    origin = _https_origin(origin)
    if not isinstance(deployment_id, str) or not deployment_id.strip():
        raise ValueError("an observed deployment ID is required")
    snapshot = root / "release/snapshots" / snapshot_id
    verified = verify_snapshot(snapshot)
    manifest = _read_json(snapshot / "manifest.json")
    if manifest["runtime"]["productionOrigin"] != origin:
        raise ValueError("deployment origin must equal the saved runtime productionOrigin")
    parent = root / "release/snapshot-deployments"
    ensure_plain_path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    path = parent / f"{record_id}.json"
    record = {"schemaVersion": 1, "recordId": record_id, "snapshotId": snapshot_id,
              "snapshotManifestSha256": verified["manifestSha256"], "deploymentId": deployment_id.strip(),
              "productionOrigin": origin, "recordedAt": datetime.now(timezone.utc).isoformat(),
              "deploymentVerification": "not-performed-by-this-tool"}
    _write_json(path, record)
    return {"status": "deployment-association-recorded", "record": str(path),
            "deploymentVerification": record["deploymentVerification"]}


def main() -> int:
    """只执行显式本地命令；不访问网络、不自动部署或读取外部秘密。"""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    create.add_argument("--snapshot-id", required=True)
    create.add_argument("--evidence", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--snapshot", type=Path, required=True)
    record = commands.add_parser("record-deployment")
    record.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    for argument in ("snapshot-id", "record-id", "deployment-id", "production-origin"):
        record.add_argument(f"--{argument}", required=True)
    args = parser.parse_args()
    try:
        if args.command == "create":
            result = create_snapshot(args.project_root, args.snapshot_id, args.evidence)
        elif args.command == "verify":
            result = verify_snapshot(args.snapshot)
        else:
            result = record_deployment(args.project_root, args.snapshot_id, args.record_id, args.deployment_id, args.production_origin)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
