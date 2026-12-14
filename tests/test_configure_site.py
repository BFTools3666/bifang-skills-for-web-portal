"""验证新站点配置的只读预览、实际落盘和内容保护。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))
from initialize_site import initialize
from configure_site import configure
from validate_harness import validate


class ConfigureSiteTests(unittest.TestCase):
    """在临时真实项目中验证从基础工程到完整配置，不依赖真实网站或网络。"""

    def setUp(self) -> None:
        """创建空配置的独立工程，并准备配置输入。"""
        self.sandbox = tempfile.TemporaryDirectory(prefix="website-configure-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name).resolve() / "site"
        initialize(SOURCE, self.root, "Test site", "test-site", True)
        self.path = self.root / ".harness/site-profile.json"
        self.profile = {"schemaVersion": 3, "status": "configured", "siteType": "blog",
                        "method": "hugo", "defaultLanguage": "en", "multilingual": False}

    def test_preview_preserves_bytes_and_returns_matching_template(self) -> None:
        """预览没有写入，并指向所选博客类型的真实模板。"""
        before = self.path.read_bytes()
        result = configure(self.root, self.profile, False)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(result["siteProfile"]["templateId"], "blog-standard")
        self.assertTrue(Path(result["contentTemplate"]).is_file())
        self.assertFalse((self.root / "docs/site").exists())

    def test_apply_updates_only_profile_and_is_idempotent(self) -> None:
        """实际保存只改变配置，不覆盖已有正文或来源摘要，重复应用无变化。"""
        content = self.root / "docs/site/content.md"
        content.parent.mkdir()
        content.write_text("User content", encoding="utf-8")
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        configure(self.root, self.profile, True)
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        changed = {p for p in before if before[p] != after[p]}
        self.assertEqual(set(before), set(after))
        self.assertEqual(changed, {Path(".harness/site-profile.json")})
        self.assertEqual(validate(self.root), [])
        self.assertEqual(configure(self.root, self.profile, True)["changes"], {})

    def test_incomplete_or_wrong_template_configuration_preserves_original(self) -> None:
        """不完整配置或跨类型模板失败时保留原有草稿。"""
        before = self.path.read_bytes()
        cases = [dict(self.profile, method=None), dict(self.profile, templateId="landing-standard"),
                 {"schemaVersion": 3, "status": "draft"}]
        for profile in cases:
            with self.assertRaises(ValueError):
                configure(self.root, profile, True)
            self.assertEqual(self.path.read_bytes(), before)

    def test_omitted_type_preserves_existing_choice(self) -> None:
        """省略类型不能把已有博客配置静默改回默认营销型。"""
        configure(self.root, self.profile, True)
        proposed = dict(self.profile)
        del proposed["siteType"]
        result = configure(self.root, proposed, True)
        self.assertEqual(result["siteProfile"]["siteType"], "blog")
        self.assertEqual(result["changes"], {})
        self.assertNotIn("siteType", proposed)

    def test_source_harness_cannot_be_configured(self) -> None:
        """拒绝把配置落到模板源，不在源创建站点事实。"""
        with self.assertRaisesRegex(ValueError, "downstream project"):
            configure(SOURCE, self.profile, False)

    def test_complete_input_repairs_invalid_existing_profile(self) -> None:
        """完整新配置可修复旧配置的语义错误。"""
        broken = json.loads(self.path.read_text(encoding="utf-8"))
        broken["method"] = "unsupported"
        self.path.write_text(json.dumps(broken), encoding="utf-8")
        configure(self.root, self.profile, True)
        self.assertEqual(validate(self.root), [])

    def test_real_cli_configures_portable_project(self) -> None:
        """在下游根使用实际命令，无需访问源脚本就可选择营销单页配置。"""
        chosen = Path(self.sandbox.name) / "chosen.json"
        selected = dict(self.profile, siteType="landing", method="plain-static")
        chosen.write_text(json.dumps(selected), encoding="utf-8")
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", "scripts/configure_site.py",
                                 "--profile", str(chosen), "--apply"], cwd=self.root,
                                capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["siteProfile"]["pageStructure"], "single-page")
        self.assertEqual(output["siteProfile"]["templateId"], "landing-standard")
        self.assertEqual(validate(self.root), [])


if __name__ == "__main__":
    unittest.main()
