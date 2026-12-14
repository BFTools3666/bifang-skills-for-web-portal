"""本地验收测试使用真实临时文件，只证明机器门禁，不冒充浏览器或上线检查。"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock

import test_audit_site as fixtures
from test_audit_site import json_bytes
from audit_site import PAGE_FAMILY_IDS, audit, sha256_artifact, sha256_source
from configure_site import configure
import local_acceptance as local


SOURCE = Path(__file__).resolve().parents[1]


class LocalAcceptanceTests(unittest.TestCase):
    """复用下游工程夹具，并分别制造本地与公开候选的通过/失败事实。"""

    def setUp(self) -> None:
        self.fixture = fixtures.SiteAuditTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        # 隔离开发时源清单由主任务统一更新；真实 CLI 也必须拿到本地模块。
        shutil.copy2(SOURCE / "scripts/local_acceptance.py", self.root / "scripts/local_acceptance.py")

    def make_report(self, *, families: dict | None = None, origin: str | None = None) -> Path:
        """生成自报证据夹具；测试结果不表示已运行视觉或交互验收。"""
        self.fixture.write_content_stage(families=families)
        self.fixture.write_implementation(origin)
        path = self.fixture.write_candidate("local-1")
        candidate = json.loads(path.read_bytes())
        (self.root / "dist/index.html").write_text(
            '<!doctype html><html lang="en"><head><title>Acme</title></head>'
            '<body><main id="home">Acme services</main><section id="features">Capabilities</section>'
            '</body></html>', encoding="utf-8")
        checks = set(local.LOCAL_CHECKS)
        if json.loads((self.root / ".harness/site-profile.json").read_bytes())["multilingual"]:
            checks.add("multilingual")
        evidence = []
        for key in sorted(checks):
            target = path.parent / f"local-{key}.txt"
            target.write_text(f"Machine test fixture for {key}; not a browser observation.", encoding="utf-8")
            evidence.append({"id": key, "status": "passed", "environment": "unit-test",
                             "observation": "Machine fixture only", "evidence": [{
                                 "path": target.name, "sha256": hashlib.sha256(target.read_bytes()).hexdigest()}]})
        report = {key: candidate[key] for key in ("schemaVersion", "status", "source", "inputs", "build",
                                                 "remainingRisks", "note")}
        report.update({
            "kind": "local-acceptance", "reportId": "local-1",
            "artifact": {"path": "dist", "sha256": sha256_artifact(self.root / "dist")},
            "previewOrigin": "http://localhost:1313",
            "pages": [{"familyId": "home", "language": "en", "path": "index.html", "anchor": None}],
            "checks": evidence, "deferred": [{"id": key, "reason": "External verification not performed"}
                                           for key in sorted(local.DEFERRED_CHECKS)],
        })
        from block_review_fixture import add_block_fixture
        add_block_fixture(self.root, report)
        report["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
        report["source"]["sha256"] = sha256_source(self.root, "dist")
        path.write_bytes(json_bytes(report))
        return path

    def edit(self, path: Path, mutate, *, refresh: bool = False) -> None:
        """修改清单并按明确测试意图重新绑定字节，避免其他门禁掩盖目标断言。"""
        report = json.loads(path.read_bytes())
        mutate(report)
        if refresh:
            report["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
            report["source"]["sha256"] = sha256_source(self.root, "dist")
            report["inputs"] = local._candidate_inputs(self.root)[0]
        path.write_bytes(json_bytes(report))

    def assert_failed(self, path: Path, fragment: str) -> None:
        result = audit(self.root, "local", path)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn(fragment, result["checks"][-1]["observation"])
        self.assertFalse(result.get("releaseEligible", False))

    def test_local_without_production_origin_is_not_candidate(self) -> None:
        """本地通过显式不具有候选资格，同报告不能送入候选门禁。"""
        path = self.make_report()
        result = audit(self.root, "local", path)
        self.assertEqual(result["status"], "passed", result)
        self.assertEqual(result["reachedStage"], "local")
        self.assertIsNone(result["candidate"])
        self.assertFalse(result["releaseEligible"])
        self.assertEqual(result["localAcceptance"], "release/local-1/manifest.json")
        self.assertEqual(audit(self.root, "candidate", path)["status"], "failed")

    def test_local_report_rejected_as_candidate_even_with_real_origin(self) -> None:
        path = self.make_report(origin="https://www.acme-marketing.com")
        result = audit(self.root, "candidate", path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("exact supported fields", result["checks"][-1]["observation"])

    def test_candidate_report_cannot_masquerade_as_local(self) -> None:
        self.fixture.write_content_stage()
        self.fixture.write_implementation()
        path = self.fixture.write_candidate()
        self.assert_failed(path, "local report requires")

    def test_every_local_check_requires_passed_evidence(self) -> None:
        """包括视觉、移动、键盘相关检查，均不能改成未跑/后置而通过。"""
        path = self.make_report()
        original = path.read_bytes()
        for key in sorted(local.LOCAL_CHECKS):
            with self.subTest(check=key):
                self.edit(path, lambda value: value["checks"].__setitem__(
                    0, dict(next(item for item in value["checks"] if item["id"] == key),
                            status="deferred")))
                self.assert_failed(path, "must be passed")
                path.write_bytes(original)
        self.edit(path, lambda value: value["checks"].pop())
        self.assert_failed(path, "lacks required checks")

    def test_deferred_is_external_only_and_explicit(self) -> None:
        path = self.make_report()
        original = path.read_bytes()
        self.edit(path, lambda value: value["deferred"].append({"id": "responsive", "reason": "No browser"}))
        self.assert_failed(path, "only external")
        path.write_bytes(original)
        self.edit(path, lambda value: value["deferred"].pop())
        self.assert_failed(path, "every external")
        path.write_bytes(original)
        self.edit(path, lambda value: value["deferred"][0].update(reason="说明本项为何后置或不适用，不表示通过。"))
        self.assert_failed(path, "replace template deferred reason")

    def test_open_content_items_block_local(self) -> None:
        path = self.make_report()
        content = self.root / "docs/site/content.md"
        original = content.read_text(encoding="utf-8")
        for current in ('"status": "resolved"', '"status": "accepted"', '"status": "not-applicable"'):
            with self.subTest(status=current):
                content.write_text(original.replace(current, '"status": "open"', 1), encoding="utf-8")
                self.edit(path, lambda value: None, refresh=True)
                self.assert_failed(path, "readiness contains open")
        content.write_text(original, encoding="utf-8")

    def test_selected_columns_require_actual_html_or_section(self) -> None:
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices.update(home="complete", features="complete")
        path = self.make_report(families=choices)
        self.assert_failed(path, "page coverage is incomplete: features:en")
        self.edit(path, lambda value: value["pages"].append({
            "familyId": "features", "language": "en", "path": "index.html", "anchor": "features"}))
        self.assertEqual(audit(self.root, "local", path)["status"], "passed")
        self.edit(path, lambda value: value["pages"][1].update(anchor="absent"))
        self.assert_failed(path, "anchor must exist exactly once")
        self.edit(path, lambda value: value["pages"][1].update(anchor=None))
        self.assert_failed(path, "targets must be distinct")

    def test_coverage_cannot_claim_omitted_family_or_unknown_language(self) -> None:
        path = self.make_report()
        original = path.read_bytes()
        self.edit(path, lambda value: value["pages"][0].update(familyId="pricing"))
        self.assert_failed(path, "must be selected")
        path.write_bytes(original)
        self.edit(path, lambda value: value["pages"][0].update(language="zh-CN"))
        self.assert_failed(path, "language must be configured")

    def test_page_paths_and_anchors_fail_closed(self) -> None:
        path = self.make_report()
        original = path.read_bytes()
        for relative in ("../index.html", "/index.html", "C:/outside.html", "missing.html", "robots.txt"):
            with self.subTest(path=relative):
                self.edit(path, lambda value: value["pages"][0].update(path=relative))
                self.assertEqual(audit(self.root, "local", path)["status"], "failed")
                path.write_bytes(original)
        self.edit(path, lambda value: value["pages"][0].update(anchor="bad id"))
        self.assert_failed(path, "HTML identifier")
        path.write_bytes(original)
        self.edit(path, lambda value: value["pages"][0].update(anchor="features"))
        html = self.root / "dist/index.html"
        html.write_text(html.read_text(encoding="utf-8") + '<div id="features"></div>', encoding="utf-8")
        self.edit(path, lambda value: None, refresh=True)
        self.assert_failed(path, "anchor must exist exactly once")

    @unittest.skipUnless(os.name == "nt", "Windows alias behavior")
    def test_case_alias_cannot_reuse_a_page_as_another_column(self) -> None:
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices.update(home="complete", features="complete")
        path = self.make_report(families=choices)
        self.edit(path, lambda value: value["pages"].append({
            "familyId": "features", "language": "en", "path": "INDEX.HTML", "anchor": None}))
        self.assert_failed(path, "targets must be distinct")

    def test_multilingual_requires_language_pages_and_check(self) -> None:
        configure(self.root, {"schemaVersion": 3, "status": "configured", "siteType": "marketing",
                             "method": "plain-static", "defaultLanguage": "en", "multilingual": True,
                             "languages": ["en", "zh-CN"], "urlStrategy": "prefix-secondary",
                             "translationWorkflow": "manual"}, True)
        path = self.make_report()
        self.assert_failed(path, "home:zh-CN")
        translated = self.root / "dist/zh-cn/index.html"
        translated.parent.mkdir()
        translated.write_text('<html lang="zh-CN"><head><title>真实网站</title></head><body>服务介绍</body></html>',
                              encoding="utf-8")
        self.edit(path, lambda value: value["pages"].append({
            "familyId": "home", "language": "zh-CN", "path": "zh-cn/index.html", "anchor": None}), refresh=True)
        self.assertEqual(audit(self.root, "local", path)["status"], "passed")
        self.edit(path, lambda value: value.update(checks=[item for item in value["checks"] if item["id"] != "multilingual"]))
        self.assert_failed(path, "multilingual")

    def test_only_exact_local_preview_origin_is_exempt_from_placeholder_scan(self) -> None:
        path = self.make_report()
        html = self.root / "dist/index.html"
        base_html = html.read_text(encoding="utf-8")
        for origin in ("http://localhost:1313", "http://127.0.0.1:8080", "http://[::1]:1313"):
            # 只改变被测链接，不删除已通过的区块，避免新内容门禁掩盖origin断言。
            html.write_text(base_html + f'<a href="{origin}/features/">Features</a>', encoding="utf-8")
            self.edit(path, lambda value: value.update(previewOrigin=origin), refresh=True)
            self.assertEqual(audit(self.root, "local", path)["status"], "passed")
        html.write_text('<a href="http://localhost:9999/">Wrong local origin</a>', encoding="utf-8")
        self.edit(path, lambda value: None, refresh=True)
        self.assert_failed(path, "placeholder URL")
        html.write_text('<a href="https://example.com/">Example</a>', encoding="utf-8")
        self.edit(path, lambda value: None, refresh=True)
        self.assert_failed(path, "placeholder URL")
        self.edit(path, lambda value: value.update(previewOrigin="https://www.acme-marketing.com"))
        self.assert_failed(path, "localhost or a loopback")

    def test_final_local_rejects_internal_copy_and_reserved_contact(self) -> None:
        """预览可继续制作，最终本地验收必须清除施工文案和占位联系信息。"""
        path = self.make_report()
        for copy, expected in (
            ("<p>本地设计预览 · 内容草稿，下载文件尚未接入</p>", "internal production note"),
            ("<p>hello@bifang.invalid</p>", "placeholder email"),
            ('<article><span class="pill">草稿</span></article>', "draft publication badge"),
        ):
            with self.subTest(copy=copy):
                (self.root / "dist/index.html").write_text(copy, encoding="utf-8")
                self.edit(path, lambda value: None, refresh=True)
                self.assert_failed(path, expected)

    def test_local_artifact_and_source_bytes_are_bound(self) -> None:
        path = self.make_report()
        artifact = self.root / "dist/index.html"
        original = artifact.read_bytes()
        artifact.write_text("changed", encoding="utf-8")
        self.assert_failed(path, "artifact sha256")
        artifact.write_bytes(original)
        self.edit(path, lambda value: None, refresh=True)
        (self.root / "index.html").write_text("changed", encoding="utf-8")
        self.assert_failed(path, "source sha256")

    def test_evidence_is_nonempty_unique_and_bound(self) -> None:
        path = self.make_report()
        original = path.read_bytes()
        self.edit(path, lambda value: value["checks"][1].update(evidence=value["checks"][0]["evidence"]))
        self.assert_failed(path, "unique and separate")
        path.write_bytes(original)
        report = json.loads(original)
        evidence = path.parent / report["checks"][0]["evidence"][0]["path"]
        evidence.write_text("", encoding="utf-8")
        self.assert_failed(path, "nonempty")
        evidence.write_text("changed", encoding="utf-8")
        self.assert_failed(path, "evidence sha256")

    def test_tail_reread_rejects_changes_during_local_audit(self) -> None:
        path = self.make_report()
        real_hash = local.sha256_source
        calls = 0
        def hash_then_change(root, artifact):
            nonlocal calls
            result = real_hash(root, artifact)
            calls += 1
            if calls == 2:
                report = json.loads(path.read_bytes())
                proof = path.parent / report["checks"][0]["evidence"][0]["path"]
                proof.write_bytes(proof.read_bytes() + b"changed")
            return result
        with mock.patch.object(local, "sha256_source", side_effect=hash_then_change):
            self.assert_failed(path, "evidence changed during audit")

    def test_enabled_analytics_can_be_locally_checked_without_runtime_origin(self) -> None:
        """已选择统计仍需真实本地接线，但不以提供方收包或正式域名阻断本地验收。"""
        from configure_analytics import configure as configure_analytics
        from integrate_analytics import integrate
        path = self.make_report()
        configure_analytics(self.root, {
            "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"], "productionOrigins": ["https://www.acme-marketing.com"],
            "providers": [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
            "events": [{"name": "page_view", "parameters": ["page_path"]}],
        }, True)
        integrate(self.root, ["index.html"], True)
        self.fixture.write_site_document("conversion.md", "conversion.md", "本地只核对配置和拒绝采集边界。")
        self.edit(path, lambda value: None, refresh=True)
        result = audit(self.root, "local", path)
        self.assertEqual(result["status"], "passed", result)
        self.assertFalse(result["releaseEligible"])

    def test_system_output_mismatch_and_failed_build_block_local(self) -> None:
        path = self.make_report()
        original = path.read_bytes()
        self.edit(path, lambda value: value["build"].update(exitCode=1))
        self.assert_failed(path, "exitCode 0")
        path.write_bytes(original)
        (self.root / "dist/robots.txt").unlink()
        self.edit(path, lambda value: None, refresh=True)
        self.assert_failed(path, "system output robots")

    def test_real_cli_reports_local_result_without_release_eligibility(self) -> None:
        path = self.make_report()
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", "scripts/audit_site.py",
                                 "--stage", "local", "--candidate", str(path)],
                                cwd=self.root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report["reachedStage"], "local")
        self.assertFalse(report["releaseEligible"])
        self.assertIsNone(report["candidate"])


if __name__ == "__main__":
    unittest.main()
