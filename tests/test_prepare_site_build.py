"""验证干净构建准备确实隔离旧页面，并保护源与未知路径。"""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))
from initialize_site import initialize
from configure_site import configure
from prepare_site_build import prepare


class PrepareSiteBuildTests(unittest.TestCase):
    """使用真实临时下游，检查输出清空与旧字节恢复位置。"""

    def setUp(self):
        """每例建立独立下游及精确运行时，无网络或正式网站。"""
        self.sandbox = tempfile.TemporaryDirectory(prefix="website-build-prepare-")
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name).resolve() / "site"
        initialize(SOURCE, self.root, "Build fixture", "build-fixture", True)
        self.configure_method("hugo")

    def configure_method(self, method):
        """只为夹具配置当前方法与真实绑定的输出名。"""
        configure(self.root, {"schemaVersion": 3, "status": "configured",
                             "siteType": "marketing", "method": method,
                             "defaultLanguage": "en", "multilingual": False}, True)
        self.output = "public" if method == "hugo" else "dist"
        runtime = self.root / "docs/site/runtime.md"
        runtime.parent.mkdir(parents=True, exist_ok=True)
        runtime.write_text("<!-- harness-runtime:v2\n" + json.dumps({
            "schemaVersion": 2, "method": method, "artifactPath": self.output,
            "productionOrigin": None}) + "\n-->\n", encoding="utf-8")

    def test_preview_and_apply_preserve_old_withdrawn_page(self):
        """预览不写盘；执行后撤稿旧页保留在备份，正式输出为空。"""
        old = self.root / self.output / "articles/withdrawn/index.html"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"previously published")
        before = {p.relative_to(self.root): p.read_bytes()
                  for p in self.root.rglob("*") if p.is_file()}
        result = prepare(self.root, "build-1")
        self.assertEqual(result["status"], "preview")
        self.assertFalse((self.root / "release").exists())
        self.assertEqual(before, {p.relative_to(self.root): p.read_bytes()
                                  for p in self.root.rglob("*") if p.is_file()})
        done = prepare(self.root, "build-1", True)
        self.assertEqual(list((self.root / self.output).iterdir()), [])
        self.assertEqual((Path(done["backupPath"]) / "articles/withdrawn/index.html").read_bytes(),
                         b"previously published")
        self.assertFalse(done["buildExecuted"])
        self.assertTrue((self.root / "release/build-backups/build-1/preparation.json").is_file())

    def test_static_first_build_and_repeat_id_never_overwrite(self):
        """首次静态打包建空 dist；同 ID 重试拒绝而不触碰后来生成文件。"""
        self.configure_method("plain-static")
        result = prepare(self.root, "static-1", True)
        self.assertIsNone(result["backupPath"])
        page = self.root / "dist/index.html"
        page.write_bytes(b"new build")
        with self.assertRaisesRegex(ValueError, "already exists"):
            prepare(self.root, "static-1", True)
        self.assertEqual(page.read_bytes(), b"new build")

    def test_empty_directory_is_preserved(self):
        """已存在空输出同样保留目录，不依赖删除。"""
        (self.root / self.output).mkdir()
        result = prepare(self.root, "empty", True)
        self.assertTrue(Path(result["backupPath"]).is_dir())
        self.assertEqual(result["previousArtifact"]["files"], 0)

    def test_source_and_escaping_id_are_rejected(self):
        """模板源和路径穿越均在写入前失败。"""
        with self.assertRaisesRegex(ValueError, "downstream"):
            prepare(SOURCE, "source", True)
        with self.assertRaisesRegex(ValueError, "build-id"):
            prepare(self.root, "../outside", True)

    def test_wrong_runtime_and_file_output_are_rejected(self):
        """不允许任意目录冒充输出，也不移动与产物目录同名的普通文件。"""
        runtime = self.root / "docs/site/runtime.md"
        good = runtime.read_text(encoding="utf-8")
        runtime.write_text(good.replace('"public"', '"docs"'), encoding="utf-8")
        with self.assertRaises(ValueError):
            prepare(self.root, "wrong", True)
        runtime.write_text(good, encoding="utf-8")
        (self.root / self.output).write_bytes(b"user file")
        with self.assertRaisesRegex(ValueError, "directory"):
            prepare(self.root, "file", True)
        self.assertEqual((self.root / self.output).read_bytes(), b"user file")

    def test_reparse_rejection_keeps_artifact(self):
        """公共路径检查发现链接时不创建备份或移动文件。"""
        (self.root / self.output).mkdir()
        with patch("prepare_site_build.ensure_plain_path", side_effect=ValueError("linked path")):
            with self.assertRaisesRegex(ValueError, "linked"):
                prepare(self.root, "linked", True)
        self.assertTrue((self.root / self.output).is_dir())
        self.assertFalse((self.root / "release").exists())

    def test_changed_output_during_preparation_stops_before_move(self):
        """输出在写入前变化即失败，避免接管仍在运行的构建。"""
        (self.root / self.output).mkdir()
        with patch("prepare_site_build._artifact_state", side_effect=[
                {"exists": True, "files": 0, "sha256": None},
                {"exists": True, "files": 1, "sha256": "changed"}]):
            with self.assertRaisesRegex(ValueError, "changed"):
                prepare(self.root, "concurrent", True)
        self.assertFalse((self.root / "release").exists())


if __name__ == "__main__":
    unittest.main()
