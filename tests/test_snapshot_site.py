"""验证本地生产基线固定、离线复核、拒绝覆盖与并发变化失败关闭。"""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

import snapshot_site as snapshot
from audit_site import sha256_artifact, sha256_source
from site_profile import normalize_profile


class SnapshotTests(unittest.TestCase):
    """使用真实文件而非候选通过夹具验证字节保全。"""

    def setUp(self) -> None:
        self.sandbox = tempfile.TemporaryDirectory(prefix="website-snapshot-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name).resolve() / "site"
        self.root.mkdir()
        self.write("harness.json", json.dumps({"schemaVersion": 1, "kind": "project", "initialized": True, "name": "Snapshot test"}))
        profile = normalize_profile({"schemaVersion": 3, "status": "configured", "siteType": "marketing",
                                     "method": "plain-static", "defaultLanguage": "en", "multilingual": False})
        self.write(".harness/site-profile.json", json.dumps(profile))
        runtime = {"schemaVersion": 2, "method": "plain-static", "artifactPath": "dist",
                   "productionOrigin": "https://www.acme-marketing.com"}
        self.write("docs/site/runtime.md", "<!-- harness-runtime:v2\n" + json.dumps(runtime) + "\n-->")
        self.write("content.txt", "Original real source content")
        self.write("dist/index.html", "<h1>Original rendered output</h1>")
        self.write("dist/assets/main.css", "body { color: black; }")
        self.write("release/candidate-a/observations.txt", "This file is not evidence of candidate acceptance.")

    def write(self, relative: str, content: str) -> Path:
        """写入夹具的实际源、产物和非通过证据。"""
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def create(self, name: str = "baseline-a") -> Path:
        """创建一次唯一快照并返回实际目录。"""
        result = snapshot.create_snapshot(self.root, name, "release/candidate-a")
        self.assertEqual(result["status"], "snapshot-created")
        return Path(result["snapshot"])

    def test_no_git_round_trip_survives_original_updates_and_move(self) -> None:
        """无需 Git；后续源码/产物/交接变化不损坏保存副本，副本可离线移动。"""
        source_hash, artifact_hash = sha256_source(self.root, "dist"), sha256_artifact(self.root / "dist")
        saved = self.create()
        manifest = json.loads((saved / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["source"]["sha256"], source_hash)
        self.assertEqual(manifest["artifact"]["sha256"], artifact_hash)
        self.assertFalse((saved / "source/release").exists())
        self.write("content.txt", "Later content")
        self.write("dist/index.html", "<h1>Later build</h1>")
        self.write("docs/site/handoff.md", "Actual later handoff")
        moved = Path(self.sandbox.name) / "offline" / saved.name
        moved.parent.mkdir()
        shutil.move(saved, moved)
        self.assertEqual(snapshot.verify_snapshot(moved)["status"], "snapshot-verified")
        self.assertEqual((moved / "source/content.txt").read_text(), "Original real source content")
        self.assertIn("not acceptance", snapshot.verify_snapshot(moved)["limitation"])

    def test_parent_and_project_git_metadata_do_not_block_or_enter_snapshot(self) -> None:
        """上级及网站根的 Git 文件/目录可保留，快照与源码身份不收录根元数据。"""
        original_root = self.root
        for as_directory in (False, True):
            with self.subTest(directory=as_directory):
                parent = Path(self.sandbox.name) / ("git-dir-parent" if as_directory else "git-file-parent")
                parent.mkdir()
                copied = parent / "site"
                shutil.copytree(original_root, copied)
                saved_metadata = []
                for location in (parent / ".git", copied / ".git"):
                    if as_directory:
                        location.mkdir()
                        saved = location / "config"
                    else:
                        saved = location
                    saved.write_bytes(b"user-owned git metadata\\n")
                    saved_metadata.append(saved)
                originals = {path: path.read_bytes() for path in saved_metadata}
                self.root = copied
                try:
                    expected = sha256_source(self.root, "dist")
                    saved = self.create("git-compatible")
                    self.assertEqual(snapshot.verify_snapshot(saved)["status"], "snapshot-verified")
                    manifest = json.loads((saved / "manifest.json").read_bytes())
                    self.assertEqual(manifest["source"]["sha256"], expected)
                    self.assertFalse((saved / "source/.git").exists())
                    self.assertFalse(any(name == ".git" or name.startswith(".git/")
                                         for name in manifest["source"]["files"]))
                    for path, original in originals.items():
                        self.assertEqual(path.read_bytes(), original)
                    # 元数据自己的后续变化也不能令网站源码基线失效。
                    saved_metadata[-1].write_bytes(b"later user metadata\\n")
                    self.assertEqual(sha256_source(self.root, "dist"), expected)
                    self.assertEqual(snapshot.verify_snapshot(saved)["status"], "snapshot-verified")
                finally:
                    self.root = original_root

    def test_parent_harness_marker_still_blocks_snapshot(self) -> None:
        """不查询上级 Git，但另一个明确 Harness 父项目仍是隔离边界。"""
        marker = self.root.parent / "harness.json"
        marker.write_text('{"schemaVersion":1,"kind":"project","initialized":true}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "another Harness project"):
            self.create()
        self.assertFalse((self.root / "release/snapshots").exists())
        self.assertIn('"kind":"project"', marker.read_text(encoding="utf-8"))

    def test_source_inventory_exactly_matches_audit_exclusions(self) -> None:
        """排除生成物、release、依赖/测试缓存，保留普通隐含文件和 .pyc 目录下正文。"""
        excluded = [".git/config", "release/old/proof.txt", "node_modules/lib/x.js", ".venv/x",
                    "test-results/x", "playwright-report/x", "x/__pycache__/cache", "x/code.pyc", "literal/__pycache__"]
        included = [".hidden", "nested/node_modules/kept", "folder.pyc/kept.txt", "docs/site/status.md"]
        for path in excluded + included:
            self.write(path, path)
        before = sha256_source(self.root, "dist")
        saved = self.create()
        manifest = json.loads((saved / "manifest.json").read_text())
        self.assertEqual(manifest["source"]["sha256"], before)
        for path in excluded:
            self.assertNotIn(path, manifest["source"]["files"])
        for path in included:
            self.assertIn(path, manifest["source"]["files"])

    def test_existing_snapshot_is_never_overwritten(self) -> None:
        """同名快照重复创建失败，既有字节完整保留。"""
        saved = self.create()
        before = sha256_artifact(saved)
        self.write("content.txt", "Changed")
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(sha256_artifact(saved), before)

    def test_existing_empty_target_is_not_replaced(self) -> None:
        """已有空目录也属于用户文件，不能通过原子改名覆盖。"""
        target = self.root / "release/snapshots/baseline-a"
        target.mkdir(parents=True)
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(list(target.iterdir()), [])

    def test_rejects_source_root_draft_and_wrong_artifact(self) -> None:
        """只有下游与实际 runtime 输出可固定，不把源模板或草稿当作完成网站。"""
        self.write("harness.json", '{"kind":"harness","initialized":false}')
        with self.assertRaisesRegex(ValueError, "downstream"):
            self.create()
        self.write("harness.json", '{"kind":"project","initialized":true}')
        (self.root / "dist/index.html").unlink()
        with self.assertRaisesRegex(ValueError, "index.html"):
            self.create()

    def test_evidence_and_ids_cannot_escape_or_include_snapshots(self) -> None:
        """证据仅可为显式 release/<id>，拒绝快照、自身、父路径及设备名。"""
        for value in ("release", "../other", "release/../candidate-a", "release/snapshots",
                      "release/snapshots/baseline-a", "release/snapshot-deployments", "release/Snapshots", "docs/site"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                snapshot.create_snapshot(self.root, "baseline-a", value)
        for value in ("../a", "CON", "nul", "", "a/b"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                snapshot.create_snapshot(self.root, value, "release/candidate-a")

    def test_common_secret_files_fail_before_copying(self) -> None:
        """不静默排除本应纳入 source 摘要的秘密，要求移至外部安全配置。"""
        for relative in (".env", ".env.local", ".env.production", "server.pem", "secrets/id_ed25519",
                         "release/candidate-a/.env", "dist/signing.pfx"):
            with self.subTest(relative=relative):
                path = self.write(relative, "private fixture")
                with self.assertRaisesRegex(ValueError, "safe external configuration"):
                    self.create()
                path.unlink()
        self.write(".env.example", "API_TOKEN=non-template-secret")
        with self.assertRaisesRegex(ValueError, "safe external configuration"):
            self.create()
        self.write(".env.example", "API_TOKEN=replace-me")
        self.write(".env.sample", "PUBLIC_NAME=replace-me")
        self.create()

    def test_each_live_input_mutation_fails_and_keeps_private_partial(self) -> None:
        """复制后任何来源/产物/证据持续变化均不得发布正式快照。"""
        real_copy = snapshot._copy_files
        for number, (section, relative) in enumerate((
                ("source", "content.txt"), ("artifact", "dist/index.html"),
                ("evidence", "release/candidate-a/observations.txt"))):
            snapshot_id = f"race-{number}"
            def copy_then_change(source: Path, destination: Path, files: dict) -> None:
                real_copy(source, destination, files)
                if destination.name == section:
                    self.write(relative, f"changed after {section} copy")
            with self.subTest(section=section), mock.patch.object(snapshot, "_copy_files", side_effect=copy_then_change):
                with self.assertRaisesRegex(ValueError, "changed during snapshot creation.*retained at"):
                    self.create(snapshot_id)
            self.assertFalse((self.root / "release/snapshots" / snapshot_id).exists())
            self.assertTrue(list((self.root / "release/snapshots").glob(f".{snapshot_id}-*")))

    def test_modified_missing_and_extra_saved_files_fail(self) -> None:
        """离线复核拒绝内容改写、删除和额外文件，不只信任清单的自报摘要。"""
        for number, action in enumerate(("modify", "delete", "extra")):
            saved = self.create(f"tamper-{number}")
            path = saved / "artifact/index.html"
            if action == "modify":
                path.write_text("changed")
            elif action == "delete":
                path.unlink()
            else:
                (saved / "source/extra.txt").write_text("unexpected")
            with self.subTest(action=action), self.assertRaisesRegex(ValueError, "differ"):
                snapshot.verify_snapshot(saved)

    def test_manifest_paths_duplicates_and_extra_fields_fail(self) -> None:
        """清单路径不能逃逸，也不接受重复字段或新增未声明语义。"""
        for number, change in enumerate(("path", "field", "duplicate")):
            saved = self.create(f"manifest-{number}")
            path = saved / "manifest.json"
            manifest = json.loads(path.read_text())
            if change == "path":
                manifest["evidence"]["originalPath"] = "../outside"
            elif change == "field":
                manifest["accepted"] = True
            if change == "duplicate":
                path.write_text(path.read_text().replace('"schemaVersion": 1', '"schemaVersion": 1, "schemaVersion": 1'))
            else:
                path.write_text(json.dumps(manifest))
            with self.subTest(change=change), self.assertRaises(ValueError):
                snapshot.verify_snapshot(saved)

    def test_symlinks_are_rejected(self) -> None:
        """源、证据、产物及已保存副本都不能借符号链接引用外部字节。"""
        outside = Path(self.sandbox.name) / "outside.txt"
        outside.write_text("external")
        for number, relative in enumerate(("linked.txt", "dist/link.txt", "release/candidate-a/link.txt")):
            link = self.root / relative
            try:
                link.symlink_to(outside)
            except OSError as exc:
                self.skipTest(f"host cannot create symlink: {exc}")
            try:
                with self.subTest(relative=relative), self.assertRaisesRegex(ValueError, "linked or reparse"):
                    self.create(f"link-{number}")
            finally:
                link.unlink()
        saved = self.create()
        (saved / "source/content.txt").unlink()
        (saved / "source/content.txt").symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "linked or reparse"):
            snapshot.verify_snapshot(saved)

    def test_deployment_association_is_separate_and_exclusive(self) -> None:
        """部署关联只记录调用方事实，不能改变快照或重复覆盖关联。"""
        saved = self.create()
        before = sha256_artifact(saved)
        result = snapshot.record_deployment(self.root, "baseline-a", "deploy-a", "observed-id",
                                            "https://www.acme-marketing.com")
        record = json.loads(Path(result["record"]).read_text())
        self.assertEqual(record["snapshotManifestSha256"], hashlib.sha256((saved / "manifest.json").read_bytes()).hexdigest())
        self.assertEqual(result["deploymentVerification"], "not-performed-by-this-tool")
        self.assertEqual(sha256_artifact(saved), before)
        with self.assertRaises(FileExistsError):
            snapshot.record_deployment(self.root, "baseline-a", "deploy-a", "other-id",
                                       "https://www.acme-marketing.com")
        with self.assertRaisesRegex(ValueError, "origin"):
            snapshot.record_deployment(self.root, "baseline-a", "deploy-b", "other-id", "https://www.other-site.com")

    def test_cli_create_verify_and_failure(self) -> None:
        """真实 CLI 产生可解析结果并对失败返回非零，不宣称验收或部署成功。"""
        script = SOURCE / "scripts/snapshot_site.py"
        created = subprocess.run([sys.executable, "-B", str(script), "create", "--project-root", str(self.root),
                                  "--snapshot-id", "cli-a", "--evidence", "release/candidate-a"], capture_output=True, text=True)
        self.assertEqual(created.returncode, 0, created.stderr + created.stdout)
        saved = json.loads(created.stdout)["snapshot"]
        verified = subprocess.run([sys.executable, "-B", str(script), "verify", "--snapshot", saved], capture_output=True, text=True)
        self.assertEqual(verified.returncode, 0, verified.stderr + verified.stdout)
        self.assertEqual(json.loads(verified.stdout)["status"], "snapshot-verified")
        failed = subprocess.run([sys.executable, "-B", str(script), "create", "--project-root", str(self.root),
                                 "--snapshot-id", "cli-a", "--evidence", "release/candidate-a"], capture_output=True, text=True)
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(json.loads(failed.stdout)["status"], "failed")


if __name__ == "__main__":
    unittest.main()
