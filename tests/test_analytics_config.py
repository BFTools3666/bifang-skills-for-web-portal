"""验证分析配置默认关闭、提供方值域、原子保存和运行时边界。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from analytics_config import initial_analytics, normalize_analytics
from configure_analytics import configure
from initialize_site import initialize
from validate_harness import validate


class AnalyticsConfigTests(unittest.TestCase):
    """配置工具只保存结构化意图，不加载脚本或伪造事件送达。"""

    def setUp(self) -> None:
        """建立带默认关闭配置的真实临时下游。"""
        self.sandbox = tempfile.TemporaryDirectory(prefix="analytics-config-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name).resolve() / "site"
        initialize(SOURCE, self.root, "Analytics fixture", "analytics-fixture", True)
        self.path = self.root / ".harness/analytics.json"
        self.google = {"schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
                       "environments": ["production"],
                       "productionOrigins": ["https://www.acme-marketing-site.com"],
                       "providers": [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
                       "events": [{"name": "cta_click", "parameters": ["cta_id", "page_id"]}]}

    def test_initial_configuration_is_disabled_and_normalized(self) -> None:
        """基础项目不会默认向第三方发送请求。"""
        result = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(result, initial_analytics())
        self.assertFalse(result["enabled"])
        self.assertEqual(result["providers"], [])
        self.assertEqual(result["environments"], ["production"])
        self.assertEqual(validate(self.root), [])

    def test_known_and_custom_provider_ids_can_be_staged_together(self) -> None:
        """Google、百度和项目适配器 ID 共享一个提供方中立契约。"""
        value = dict(self.google, providers=[
            {"type": "google-analytics", "measurementId": "G-ABCD1234"},
            {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789ABCDEF"},
            {"type": "custom", "adapterId": "approved-provider"},
            {"type": "custom", "adapterId": "another-provider"},
        ])
        result = normalize_analytics(value)
        self.assertEqual(result["providers"][0], value["providers"][0])
        self.assertEqual(result["providers"][1]["siteId"], "0123456789abcdef0123456789abcdef")
        self.assertEqual(result["providers"][2], value["providers"][2])
        self.assertEqual(result["providers"][3], value["providers"][3])

    def test_builtin_provider_ids_are_unique_and_invalid_apply_preserves_config(self) -> None:
        """同类不同 ID 也失败关闭；预览/保存都不能覆盖原配置或默选首个。"""
        configure(self.root, self.google, True)
        before = self.path.read_bytes()
        variants = [
            [{"type": "google-analytics", "measurementId": "G-ABCD1234"},
             {"type": "google-analytics", "measurementId": "G-SECOND5678"}],
            [{"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
             {"type": "baidu-analytics", "siteId": "abcdef0123456789abcdef0123456789"}],
        ]
        for providers in variants:
            for enabled in (False, True):
                value = dict(self.google, providers=providers, enabled=enabled)
                for apply in (False, True):
                    with self.subTest(providers=providers, enabled=enabled, apply=apply):
                        with self.assertRaisesRegex(ValueError, "only one .* provider"):
                            configure(self.root, value, apply)
                        self.assertEqual(self.path.read_bytes(), before)

    def test_baidu_page_view_requires_page_path_allowlist(self) -> None:
        """百度 PV 分发需要明确的根相对 page_path，不能退化成普通事件。"""
        providers = [{
            "type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef",
        }]
        invalid = dict(self.google, providers=providers,
                       events=[{"name": "page_view", "parameters": ["language"]}])
        with self.assertRaisesRegex(ValueError, "page_path"):
            normalize_analytics(invalid)
        valid = dict(invalid, events=[{
            "name": "page_view", "parameters": ["page_path", "language"],
        }])
        self.assertEqual(normalize_analytics(valid)["events"][0]["parameters"],
                         ["page_path", "language"])

    def test_invalid_or_raw_script_configuration_is_rejected(self) -> None:
        """错误 ID、重复发送、个人字段和任意脚本不能绕过配置边界。"""
        cases = [
            dict(self.google, providers=[]),
            dict(self.google, providers=[{"type": "google-analytics", "measurementId": "UA-OLD"}]),
            dict(self.google, providers=[{"type": "baidu-analytics", "siteId": "too-short"}]),
            dict(self.google, providers=[{"type": "custom", "adapterId": "approved", "script": "alert(1)"}]),
            dict(self.google, providers=self.google["providers"] * 2),
            dict(self.google, events=[{"name": "lead", "parameters": ["email"]}]),
            dict(self.google, events=[{"name": "cta_click", "parameters": ["user_email"]}]),
            dict(self.google, environments=["preview"]),
            dict(self.google, productionOrigins=[]),
            dict(self.google, productionOrigins=["http://www.acme-marketing-site.com"]),
            dict(self.google, productionOrigins=["https://*.acme-marketing-site.com"]),
            dict(self.google, productionOrigins=["https://bad_host.acme-marketing-site.com"]),
            dict(self.google, productionOrigins=["https://例子.acme-marketing-site.com"]),
            dict(self.google, productionOrigins=["https://www.acme-marketing-site.com:0"]),
            dict(self.google, snippet="<script></script>"),
        ]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_analytics(value)

    def test_exact_origins_are_normalized_before_duplicate_check(self) -> None:
        """主机大小写、IPv6 和默认 443 端口产生稳定且不重复的精确 origin。"""
        value = dict(self.google, productionOrigins=["https://WWW.ACME-MARKETING-SITE.COM:443/"])
        self.assertEqual(normalize_analytics(value)["productionOrigins"],
                         ["https://www.acme-marketing-site.com"])
        value = dict(self.google, productionOrigins=["https://[2606:4700:4700::1111]:8443"])
        self.assertEqual(normalize_analytics(value)["productionOrigins"],
                         ["https://[2606:4700:4700::1111]:8443"])
        with self.assertRaisesRegex(ValueError, "duplicates"):
            normalize_analytics(dict(self.google, productionOrigins=[
                "https://www.acme-marketing-site.com", "https://WWW.ACME-MARKETING-SITE.COM:443/",
            ]))

    def test_non_public_dns_names_are_rejected_without_dns_lookup(self) -> None:
        """只按 origin 语法和保留名称规则拒绝非生产 DNS 名，不查询解析或归属。"""
        accepted = dict(self.google, productionOrigins=["https://unresolved-fixture.acme-marketing-site.com"])
        self.assertEqual(normalize_analytics(accepted)["productionOrigins"],
                         ["https://unresolved-fixture.acme-marketing-site.com"])
        rejected = [
            "https://localhost", "https://metrics.localhost", "https://intranet",
            "https://service.local", "https://service.test", "https://service.invalid",
            "https://service.example", "https://example.com", "https://metrics.example.com",
            "https://example.net", "https://metrics.example.net", "https://example.org",
            "https://metrics.example.org",
        ]
        for origin in rejected:
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                normalize_analytics(dict(self.google, productionOrigins=[origin]))

    def test_only_globally_routable_ip_literals_are_accepted(self) -> None:
        """公网 IPv4/IPv6 可用，私网、回环、链路本地、保留和文档地址均拒绝。"""
        accepted = dict(self.google, productionOrigins=[
            "https://8.8.8.8", "https://[2606:4700:4700::1111]",
        ])
        self.assertEqual(normalize_analytics(accepted)["productionOrigins"],
                         ["https://8.8.8.8", "https://[2606:4700:4700::1111]"])
        rejected = [
            "https://10.0.0.1", "https://127.0.0.1", "https://169.254.1.1",
            "https://192.0.2.1", "https://203.0.113.1", "https://100.64.0.1",
            "https://240.0.0.1", "https://0.0.0.0", "https://[::1]",
            "https://[fe80::1]", "https://[2001:db8::1]", "https://[::]",
            "https://[2606:4700:4700::1111%25eth0]",
            "https://999.999.999.999",
        ]
        for origin in rejected:
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                normalize_analytics(dict(self.google, productionOrigins=[origin]))

    def test_preview_and_apply_change_only_analytics_fact(self) -> None:
        """预览零写入，应用只替换分析配置且不声称已接入运行时。"""
        before_bytes = self.path.read_bytes()
        preview = configure(self.root, self.google, False)
        self.assertEqual(self.path.read_bytes(), before_bytes)
        self.assertEqual(preview["runtimeIntegration"], "not-checked")
        self.assertFalse(preview["eventsSentByCommand"])
        self.assertEqual(preview["providerDelivery"], "not-checked")
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        applied = configure(self.root, self.google, True)
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual({path for path in before if before[path] != after[path]},
                         {Path(".harness/analytics.json")})
        self.assertTrue(applied["requestedEnabled"])
        self.assertFalse(applied["runtimeModified"])
        self.assertEqual(validate(self.root), [])
        self.assertEqual(configure(self.root, self.google, True)["changes"], {})

    def test_valid_input_repairs_semantically_invalid_existing_fact(self) -> None:
        """手工损坏配置后可用完整正确输入修复，不要求坏配置先通过自检。"""
        self.path.write_text(json.dumps(dict(initial_analytics(), enabled="false")), encoding="utf-8")
        self.assertTrue(validate(self.root))
        configure(self.root, self.google, True)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), self.google)
        self.assertEqual(validate(self.root), [])

    def test_missing_fact_can_be_previewed_and_created_without_overwrite(self) -> None:
        """旧项目完成工程层升级后，可安全补建缺失的分析事实。"""
        self.path.unlink()
        self.assertTrue(validate(self.root))
        preview = configure(self.root, self.google, False)
        self.assertFalse(self.path.exists())
        self.assertEqual(preview["changes"]["configuration"]["before"], "missing")
        configure(self.root, self.google, True)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), self.google)
        self.assertEqual(validate(self.root), [])

    def test_project_specific_skills_do_not_block_configuration(self) -> None:
        """终端项目可以保留自己的 Skill，源 Harness 仍要求精确内置集合。"""
        custom = self.root / ".agents/skills/project-copy-edit/SKILL.md"
        custom.parent.mkdir()
        custom.write_text("---\nname: project-copy-edit\ndescription: Project-owned copy editing.\n---\n",
                          encoding="utf-8")
        self.assertEqual(validate(self.root), [])
        self.assertEqual(configure(self.root, self.google, False)["status"], "preview")

    def test_source_harness_cannot_store_project_tracking(self) -> None:
        """模板源不接收具体网站的统计 ID。"""
        with self.assertRaisesRegex(ValueError, "downstream project"):
            configure(SOURCE, self.google, False)

    def test_real_cli_accepts_baidu_configuration_after_id_is_replaced(self) -> None:
        """下游可通过实际命令预览和保存百度统计配置。"""
        chosen = Path(self.sandbox.name) / "chosen.json"
        value = dict(self.google, providers=[{
            "type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef",
        }])
        chosen.write_text(json.dumps(value), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "scripts/configure_analytics.py",
             "--config", str(chosen), "--apply"], cwd=self.root,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["analyticsConfig"]["providers"][0]["type"], "baidu-analytics")
        self.assertEqual(validate(self.root), [])

    def test_unedited_examples_fail_closed(self) -> None:
        """未编辑示例以及只替换统计 ID 的示例都不能保存。"""
        for filename in ("analytics.google.example.json", "analytics.baidu.example.json"):
            value = json.loads((SOURCE / "templates" / filename).read_text(encoding="utf-8"))
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                normalize_analytics(value)
            if filename.startswith("analytics.google"):
                value["providers"][0]["measurementId"] = "G-ABCD1234"
            else:
                value["providers"][0]["siteId"] = "0123456789abcdef0123456789abcdef"
            with self.subTest(filename=filename, replacement="id-only"), self.assertRaises(ValueError):
                normalize_analytics(value)


if __name__ == "__main__":
    unittest.main()
