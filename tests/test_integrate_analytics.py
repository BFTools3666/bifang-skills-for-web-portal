"""验证受管分析运行时的预览、门禁、marker 与状态清单。"""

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

from configure_analytics import configure as configure_analytics
from configure_site import configure as configure_site
from initialize_site import initialize
import integrate_analytics as integration_module
from integrate_analytics import END_MARKER, START_MARKER, inspect_integration, integrate


def profile(method: str) -> dict:
    """返回两种路线共享的最小完整站点配置。"""
    return {"schemaVersion": 3, "status": "configured", "siteType": "marketing",
            "templateId": "marketing-standard", "pageStructure": "multi-page",
            "method": method, "defaultLanguage": "zh-CN", "multilingual": False,
            "languages": ["zh-CN"], "urlStrategy": "single",
            "translationWorkflow": "not-applicable"}


def enabled_config(measurement_id: str = "G-ABCD1234") -> dict:
    """包含三个提供方和一个固定事件的测试配置。"""
    return {"schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"],
            "productionOrigins": ["https://www.acme.cn"],
            "providers": [
                {"type": "google-analytics", "measurementId": measurement_id},
                {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
                {"type": "custom", "adapterId": "local-adapter"},
            ],
            "events": [{"name": "cta_click", "parameters": ["cta_id", "page_id"]}]}


class IntegrateAnalyticsTests(unittest.TestCase):
    """每个测试使用完整下游项目，避免依赖网络或真实提供方。"""

    def setUp(self) -> None:
        self.sandbox = tempfile.TemporaryDirectory(prefix="analytics-runtime-test-")
        self.addCleanup(self.sandbox.cleanup)

    def make_project(self, method: str) -> tuple[Path, str]:
        root = Path(self.sandbox.name).resolve() / method
        initialize(SOURCE, root, f"{method} fixture", f"{method}-fixture", True)
        configure_site(root, profile(method), True)
        if method == "hugo":
            entry = "layouts/_default/baseof.html"
        else:
            entry = "pages/about/index.html"
        path = root / entry
        path.parent.mkdir(parents=True)
        path.write_bytes(b"<!doctype html>\r\n<html><head><title>x</title></head><body></body></html>\r\n")
        return root, entry

    @staticmethod
    def files(root: Path) -> dict[str, bytes]:
        return {path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()}

    def test_preview_is_zero_write_and_apply_is_limited_and_idempotent(self) -> None:
        """预览不写入；应用仅触及显式入口、受管 JS 和清单。"""
        root, entry = self.make_project("plain-static")
        before = self.files(root)
        preview = integrate(root, [entry], False)
        self.assertEqual(self.files(root), before)
        self.assertEqual(preview["priorIntegration"], "not-installed")
        self.assertEqual(set(preview["changes"]), {
            entry, "assets/harness/analytics.js", ".harness/analytics-integration.json",
        })

        applied = integrate(root, [entry], True)
        after = self.files(root)
        changed_existing = {name for name in before if before[name] != after.get(name)}
        created = set(after) - set(before)
        self.assertEqual(changed_existing, {entry})
        self.assertEqual(created, {
            "assets/harness/analytics.js", ".harness/analytics-integration.json",
        })
        self.assertFalse(applied["networkRequestsByCommand"])
        stable = self.files(root)
        repeated = integrate(root, [entry], True)
        self.assertEqual(repeated["changes"], [])
        self.assertEqual(repeated["priorIntegration"], "current")
        self.assertEqual(self.files(root), stable)

    def test_plain_static_relative_path_and_hugo_relurl_are_method_specific(self) -> None:
        """嵌套静态页使用相对路径，Hugo 模板使用 relURL。"""
        for method, expected, managed in (
            ("plain-static", "../../assets/harness/analytics.js", "assets/harness/analytics.js"),
            ("hugo", '{{ "harness/analytics.js" | relURL }}', "static/harness/analytics.js"),
        ):
            with self.subTest(method=method):
                root, entry = self.make_project(method)
                result = integrate(root, [entry], True)
                html = (root / entry).read_text(encoding="utf-8")
                self.assertIn(expected, html)
                self.assertEqual(html.count(START_MARKER.decode()), 1)
                self.assertEqual(html.count(END_MARKER.decode()), 1)
                self.assertEqual(result["managedScript"], managed)

    def test_disabled_loader_contains_no_provider_endpoint_or_identifier(self) -> None:
        """默认关闭安装本地 API，但公开 JS 不包含远程端点或备用 ID。"""
        root, entry = self.make_project("plain-static")
        # 关闭配置即使保留提供方草稿，也不得把它们输出到运行时。
        draft = enabled_config()
        draft["enabled"] = False
        configure_analytics(root, draft, True)
        integrate(root, [entry], True)
        script = (root / "assets/harness/analytics.js").read_text(encoding="utf-8")
        for forbidden in ("googletagmanager.com", "hm.baidu.com", "G-ABCD1234",
                          "0123456789abcdef0123456789abcdef", "local-adapter"):
            self.assertNotIn(forbidden, script)
        self.assertIn("HarnessAnalytics", script)
        self.assertIn('"enabled":false', script)

    def test_enabled_loader_has_origin_consent_and_event_gates(self) -> None:
        """启用运行时只在精确正式 origin 与同意后加载，并拒绝目录外字段。"""
        root, entry = self.make_project("plain-static")
        configure_analytics(root, enabled_config(), True)
        integrate(root, [entry], True)
        script = (root / "assets/harness/analytics.js").read_text(encoding="utf-8")
        self.assertIn("https://www.acme.cn", script)
        self.assertIn("window.location.origin", script)
        self.assertIn("consentGranted", script)
        self.assertIn("EVENT_RULES", script)
        self.assertIn("allowed.indexOf(key) === -1", script)
        self.assertIn("https://www.googletagmanager.com/gtag/js?id=", script)
        self.assertIn("https://hm.baidu.com/hm.js?", script)
        self.assertIn("send_page_view: false", script)
        self.assertIn('window.gtag("consent", "default"', script)
        self.assertIn('window.gtag("consent", "update"', script)
        self.assertIn('window["ga-disable-"', script)
        self.assertIn('[\"_setAutoPageview\", false]', script)
        self.assertIn("HarnessAnalyticsAdapters", script)
        self.assertIn("hasOwnProperty.call(registry, adapterId)", script)
        self.assertNotIn("email", script)

    def test_generated_javascript_enforces_runtime_gates_in_node(self) -> None:
        """Node 模拟浏览器，观察 origin、同意、单次加载、事件和本地 adapter 门禁。"""
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is unavailable for generated JavaScript behavior test")
        root, entry = self.make_project("plain-static")
        configure_analytics(root, enabled_config(), True)
        integrate(root, [entry], True)
        script_path = root / "assets/harness/analytics.js"
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
function run(origin, includeAdapter = true) {
  const state = { scripts: [], initialized: 0, tracked: [], consents: [] };
  const adapters = includeAdapter ? {
    "local-adapter": {
      setConsent(granted) { state.consents.push(granted); },
      initialize() { state.initialized += 1; },
      track(name, parameters) { state.tracked.push([name, parameters]); }
    }
  } : {};
  const window = {
    location: { origin },
    HarnessAnalyticsAdapters: adapters
  };
  const document = {
    createElement(name) { check(name === "script", "unexpected element"); return {}; },
    head: { appendChild(script) { state.scripts.push(script.src); } }
  };
  vm.runInNewContext(source, { window, document }, { filename: "analytics.js" });
  return { state, window, api: window.HarnessAnalytics };
}

const allowed = run("https://www.acme.cn");
check(allowed.state.scripts.length === 0, "provider loaded before consent");
check(allowed.state.initialized === 0, "custom adapter initialized before consent");
check(allowed.state.consents.length === 0, "custom adapter received consent before choice");
check(allowed.api.track("cta_click", { cta_id: "hero", page_id: "home" }) === false,
      "event passed before consent");
check(allowed.api.setConsent(true) === true, "consent was rejected");
check(allowed.state.scripts.length === 2, "configured remote providers did not load once");
check(allowed.state.scripts.some(value => value.startsWith("https://www.googletagmanager.com/")),
      "Google script missing");
check(allowed.state.scripts.some(value => value.startsWith("https://hm.baidu.com/")),
      "Baidu script missing");
check(allowed.state.initialized === 1, "custom adapter did not initialize once");
check(allowed.state.consents.length === 1 && allowed.state.consents[0] === true,
      "custom adapter did not receive granted consent");
check(allowed.window.dataLayer.some(value => value[0] === "consent" && value[1] === "default"),
      "Google default consent was not queued");
check(allowed.window.dataLayer.some(value => value[0] === "consent" && value[1] === "update"
      && value[2].analytics_storage === "granted"), "Google grant was not queued");
allowed.api.setConsent(true);
check(allowed.state.scripts.length === 2 && allowed.state.initialized === 1,
      "providers loaded more than once");
check(allowed.state.consents.length === 1, "unchanged consent was sent twice");
check(allowed.api.track("cta_click", { cta_id: "hero", page_id: "home" }) === true,
      "allowed event was rejected");
check(allowed.state.tracked.length === 1, "custom adapter did not receive allowed event");
check(allowed.api.track("unknown_event", {}) === false, "unknown event was accepted");
check(allowed.api.track("cta_click", { cta_id: "hero", email: "no" }) === false,
      "extra field was accepted");
check(allowed.api.track("cta_click", { cta_id: "alice@example.com" }) === false,
      "non-identifier value was accepted");
check(allowed.api.track("cta_click", { cta_id: { email: "hidden" } }) === false,
      "object value was accepted");
check(allowed.state.tracked.length === 1, "rejected event reached custom adapter");
let replacementConsentCalls = 0;
allowed.window.HarnessAnalyticsAdapters["local-adapter"] = {
  setConsent() { replacementConsentCalls += 1; }, initialize() {}, track() {}
};
allowed.api.setConsent(false);
check(allowed.state.consents.length === 2 && allowed.state.consents[1] === false,
      "custom adapter did not receive withdrawal");
check(allowed.window["ga-disable-G-ABCD1234"] === true,
      "Google disable flag was not set after withdrawal");
check(allowed.window.dataLayer.some(value => value[0] === "consent" && value[1] === "update"
      && value[2].analytics_storage === "denied"), "Google withdrawal was not queued");
check(allowed.api.track("cta_click", { cta_id: "hero" }) === false,
      "event passed after consent withdrawal");
check(allowed.state.tracked.length === 1, "withdrawn event reached custom adapter");
allowed.api.setConsent(true);
check(allowed.window["ga-disable-G-ABCD1234"] === false,
      "Google disable flag was not cleared after re-consent");
check(allowed.api.track("cta_click", { cta_id: "again" }) === true,
      "event did not resume after renewed consent");
check(allowed.state.tracked.length === 2, "renewed event did not reach custom adapter");
check(replacementConsentCalls === 0, "registry replacement changed the initialized adapter");

const denied = run("https://other.acme.cn");
denied.api.setConsent(true);
check(denied.state.scripts.length === 0, "provider loaded on a non-allowlisted origin");
check(denied.state.initialized === 0, "custom adapter initialized on a non-allowlisted origin");
check(denied.api.track("cta_click", { cta_id: "hero" }) === false,
      "event passed on a non-allowlisted origin");

const missing = run("https://www.acme.cn", false);
missing.api.setConsent(true);
check(missing.state.scripts.length === 0, "remote provider loaded despite missing custom adapter");
check(missing.api.status().providersStarted === false, "missing custom adapter reported started");
check(String(missing.api.status().providerError).startsWith("custom-adapter-unavailable"),
      "missing custom adapter did not expose a local readiness error");
check(missing.api.track("cta_click", { cta_id: "hero" }) === false,
      "missing custom adapter reported a dispatched event");
process.stdout.write("ok");
'''
        result = subprocess.run([node, "-e", driver, str(script_path)], capture_output=True,
                                text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "ok")

    def test_baidu_page_view_uses_pv_command_and_valid_root_path(self) -> None:
        """百度 page_view 映射到 _trackPageview，查询串或非根路径在分发前拒绝。"""
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is unavailable for generated JavaScript behavior test")
        root, entry = self.make_project("plain-static")
        value = {
            "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"], "productionOrigins": ["https://www.acme.cn"],
            "providers": [{
                "type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef",
            }],
            "events": [{"name": "page_view", "parameters": ["page_path"]}],
        }
        configure_analytics(root, value, True)
        integrate(root, [entry], True)
        script_path = root / "assets/harness/analytics.js"
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
const window = { location: { origin: "https://www.acme.cn" } };
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
window.HarnessAnalytics.setConsent(true);
check(window.HarnessAnalytics.track("page_view", { page_path: "/about" }) === true,
      "valid page view was rejected");
check(window._hmt.some(value => value[0] === "_trackPageview" && value[1] === "/about"),
      "page view did not use _trackPageview");
check(!window._hmt.some(value => value[0] === "_trackEvent" && value[1] === "page_view"),
      "page view was incorrectly sent as an event");
check(window.HarnessAnalytics.track("page_view", { page_path: "about" }) === false,
      "non-root page path was accepted");
check(window.HarnessAnalytics.track("page_view", { page_path: "/about?email=x" }) === false,
      "query-bearing page path was accepted");
process.stdout.write("ok");
'''
        result = subprocess.run([node, "-e", driver, str(script_path)], capture_output=True,
                                text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "ok")

    def test_partial_duplicate_or_reversed_markers_fail_closed(self) -> None:
        """不完整、重复或倒序 marker 不会被猜测性修复。"""
        cases = (
            START_MARKER,
            START_MARKER + b"\n" + START_MARKER + b"\n" + END_MARKER,
            END_MARKER + b"\n" + START_MARKER,
        )
        root, entry = self.make_project("plain-static")
        for index, marker in enumerate(cases):
            with self.subTest(index=index):
                path = root / entry
                path.write_bytes(b"<html><head>" + marker + b"</head></html>")
                before = self.files(root)
                with self.assertRaisesRegex(ValueError, "marker"):
                    integrate(root, [entry], True)
                self.assertEqual(self.files(root), before)

    def test_existing_marker_update_preserves_every_byte_outside_managed_region(self) -> None:
        """已有受管区只替换区内字节，BOM、换行和其余模板保持原样。"""
        root, entry = self.make_project("plain-static")
        path = root / entry
        integrate(root, [entry], True)
        installed = path.read_bytes()
        start = installed.index(START_MARKER)
        end = installed.index(END_MARKER) + len(END_MARKER)
        original = installed[:start] + START_MARKER + b"\r\nold managed content\r\n" + END_MARKER + installed[end:]
        original_end = original.index(END_MARKER) + len(END_MARKER)
        path.write_bytes(original)
        integrate(root, [entry], True)
        updated = path.read_bytes()
        new_start = updated.index(START_MARKER)
        new_end = updated.index(END_MARKER) + len(END_MARKER)
        self.assertEqual(updated[:new_start], original[:start])
        self.assertEqual(updated[new_end:], original[original_end:])

    def test_owned_marker_must_remain_inside_head_and_unowned_marker_is_rejected(self) -> None:
        """清单不能让 body marker 变成 current，新入口也不能接管偶然同名 marker。"""
        root, entry = self.make_project("plain-static")
        integrate(root, [entry], True)
        path = root / entry
        installed = path.read_bytes()
        start = installed.index(START_MARKER)
        end = installed.index(END_MARKER) + len(END_MARKER)
        block = installed[start:end]
        moved = installed[:start] + installed[end:]
        moved = moved.replace(b"</body>", block + b"</body>")
        path.write_bytes(moved)
        self.assertEqual(inspect_integration(root)["status"], "invalid")
        with self.assertRaisesRegex(ValueError, "marker conflict"):
            integrate(root, [entry], True)

        second_root, second_entry = self.make_project("hugo")
        second_path = second_root / second_entry
        second_path.write_bytes(
            b"<html><head>" + START_MARKER + b"x" + END_MARKER + b"</head><body></body></html>"
        )
        with self.assertRaisesRegex(ValueError, "unowned analytics marker"):
            integrate(second_root, [second_entry], True)

    def test_marker_inside_comment_or_template_is_not_current(self) -> None:
        """仅位于 head 不足以证明脚本可执行；外层注释和 template 都失败关闭。"""
        for method, wrapper_start, wrapper_end in (
            ("plain-static", b"<!-- wrapper ", b" -->"),
            ("hugo", b"<template>", b"</template>"),
        ):
            with self.subTest(wrapper=wrapper_start):
                root, entry = self.make_project(method)
                integrate(root, [entry], True)
                path = root / entry
                installed = path.read_bytes()
                start = installed.index(START_MARKER)
                end = installed.index(END_MARKER) + len(END_MARKER)
                path.write_bytes(installed[:start] + wrapper_start + installed[start:end]
                                 + wrapper_end + installed[end:])
                inspection = inspect_integration(root)
                self.assertEqual(inspection["status"], "invalid")
                self.assertTrue(any("non-executable" in error for error in inspection["errors"]))

    def test_manifest_cannot_drop_an_entry_while_its_marker_remains(self) -> None:
        """手工缩减清单不能把仍加载分析的页面隐藏在 current 状态之外。"""
        root, first = self.make_project("plain-static")
        second = "index.html"
        (root / second).write_text("<html><head></head><body></body></html>", encoding="utf-8")
        integrate(root, [first, second], True)
        manifest_path = root / ".harness/analytics-integration.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["entries"] = [first]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        inspection = inspect_integration(root)
        self.assertEqual(inspection["status"], "invalid")
        self.assertTrue(any("outside the manifest" in error for error in inspection["errors"]))
        with self.assertRaisesRegex(ValueError, "outside the integration manifest"):
            integrate(root, [first], False)

    def test_copied_static_page_requires_explicit_registration_and_updates_depth(self) -> None:
        """复制页先报告缺口，显式登记只规范受管块并保留外部脚本和页面字节。"""
        root, first = self.make_project("plain-static")
        integrate(root, [first], True)
        copied = "en/news/launch/deep/index.html"
        target = root / copied
        target.parent.mkdir(parents=True)
        source = (root / first).read_bytes()
        source = source.replace(b"</body>", b'<script src="local-page.js"></script></body>')
        target.write_bytes(source)
        self.assertEqual(inspect_integration(root)["status"], "invalid")
        before = self.files(root)
        with self.assertRaisesRegex(ValueError, "outside the integration manifest"):
            integrate(root, [first], False)
        self.assertEqual(self.files(root), before)
        preview = integrate(root, [first, copied], False)
        self.assertEqual(preview["adoptedCopiedEntries"], [copied])
        self.assertEqual(self.files(root), before)
        result = integrate(root, [first, copied], True)
        self.assertEqual(result["adoptedCopiedEntries"], [copied])
        updated = target.read_bytes()
        self.assertIn(b'../../../../assets/harness/analytics.js', updated)
        self.assertEqual(updated.split(START_MARKER)[0], source.split(START_MARKER)[0])
        self.assertEqual(updated.split(END_MARKER)[1], source.split(END_MARKER)[1])
        self.assertEqual(inspect_integration(root)["status"], "current")
        self.assertEqual(integrate(root, [first, copied], True)["changes"], [])

    def test_unmarked_nested_public_page_is_not_silently_current(self) -> None:
        """无标记的新公开页也必须登记，不能只依赖孤儿标记搜索发现漏接。"""
        root, first = self.make_project("plain-static")
        integrate(root, [first], True)
        second = "en/docs/tutorial/deep/PAGE.HTML"
        target = root / second
        target.parent.mkdir(parents=True)
        target.write_text("<html><head></head><body>new article</body></html>", encoding="utf-8")
        inspection = inspect_integration(root)
        self.assertEqual(inspection["status"], "invalid")
        self.assertTrue(any(second in error and "missing" in error for error in inspection["errors"]))
        before = self.files(root)
        with self.assertRaisesRegex(ValueError, "cover all public HTML"):
            integrate(root, [first], True)
        self.assertEqual(self.files(root), before)
        integrate(root, [first, second], True)
        self.assertEqual(inspect_integration(root)["status"], "current")

    def test_static_scan_excludes_engineering_artifacts_and_nested_dependencies(self) -> None:
        """工程和输出 HTML 不参与接入，普通嵌套公开页面仍扫描且不越界写入。"""
        root, entry = self.make_project("plain-static")
        excluded = ["docs/sample.html", "templates/page.html", "examples/example.html",
                    "scripts/sample.html", "release/old/site.html", "dist/index.html",
                    "public/index.html", "tests/fixture.html", "pages/node_modules/pkg/index.html",
                    ".agents/example.html"]
        for relative in excluded:
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"<html><head></head><body>" + START_MARKER + b"not-managed</body></html>")
        originals = {relative: (root / relative).read_bytes() for relative in excluded}
        integrate(root, [entry], True)
        self.assertEqual(inspect_integration(root)["status"], "current")
        self.assertEqual({relative: (root / relative).read_bytes() for relative in excluded}, originals)
        with self.assertRaisesRegex(ValueError, "public source HTML"):
            integrate(root, [entry, "docs/sample.html"], False)

    def test_tampered_copied_marker_fails_before_any_write(self) -> None:
        """合法复制页中的受管块若被插入未知脚本，也不能借显式 entry 接管。"""
        root, first = self.make_project("plain-static")
        integrate(root, [first], True)
        second = "new/index.html"
        target = root / second
        target.parent.mkdir(parents=True)
        source = (root / first).read_bytes()
        cases = [
            source.replace(END_MARKER, b'<script src="unknown.js"></script>' + END_MARKER),
            source.replace(b"../../assets/harness/analytics.js", b"https://unknown.invalid/script.js"),
            source.replace(START_MARKER, b"<template>" + START_MARKER).replace(
                END_MARKER, END_MARKER + b"</template>"),
        ]
        for candidate in cases:
            with self.subTest(candidate=candidate):
                target.write_bytes(candidate)
                before = self.files(root)
                with self.assertRaisesRegex(ValueError, "exact managed match|non-executable"):
                    integrate(root, [first, second], True)
                self.assertEqual(self.files(root), before)

    def test_first_install_does_not_adopt_an_unowned_standard_block_or_script(self) -> None:
        """无既有清单时不以标准外观授权接管标记，也不覆盖已有未知加载器。"""
        root, entry = self.make_project("plain-static")
        path = root / entry
        original = path.read_bytes()
        block = integration_module._marker_block(entry, "plain-static", b"\r\n")
        path.write_bytes(original.replace(b"</head>", block + b"</head>"))
        before = self.files(root)
        with self.assertRaisesRegex(ValueError, "unowned analytics marker"):
            integrate(root, [entry], True)
        self.assertEqual(self.files(root), before)
        path.write_bytes(original)
        script = root / "assets/harness/analytics.js"
        script.parent.mkdir(parents=True)
        script.write_text("window.userOwnedAnalytics = true;", encoding="utf-8")
        before = self.files(root)
        with self.assertRaisesRegex(ValueError, "refusing overwrite"):
            integrate(root, [entry], True)
        self.assertEqual(self.files(root), before)

    def test_deleted_entry_can_be_pruned_but_live_entry_cannot_be_dropped(self) -> None:
        """已删除的旧页面可从清单撤销；仍存在的受管页必须继续显式列出。"""
        root, first = self.make_project("plain-static")
        second = "index.html"
        (root / second).write_text("<html><head></head><body></body></html>", encoding="utf-8")
        integrate(root, [first, second], True)
        with self.assertRaisesRegex(ValueError, "retain previously managed"):
            integrate(root, [second], False)
        (root / first).unlink()
        self.assertEqual(inspect_integration(root)["status"], "invalid")
        before = self.files(root)
        preview = integrate(root, [second], False)
        self.assertEqual(preview["removedEntries"], [first])
        self.assertEqual(self.files(root), before)
        result = integrate(root, [second], True)
        self.assertEqual(result["removedEntries"], [first])
        self.assertEqual(inspect_integration(root)["status"], "current")

    def test_moved_only_page_reuses_prior_managed_block(self) -> None:
        """唯一页面移动后仍能按旧受管块核对来源，并修正新路径深度和清单。"""
        root, first = self.make_project("plain-static")
        integrate(root, [first], True)
        moved = "index.html"
        (root / first).rename(root / moved)
        result = integrate(root, [moved], True)
        self.assertEqual(result["removedEntries"], [first])
        self.assertEqual(result["adoptedCopiedEntries"], [moved])
        self.assertIn(b'src="assets/harness/analytics.js"', (root / moved).read_bytes())
        self.assertEqual(inspect_integration(root)["status"], "current")

    def test_new_public_page_during_apply_does_not_leave_current_manifest(self) -> None:
        """安装期间出现未登记页面时中止，不能发布覆盖不完整的 current 清单。"""
        root, entry = self.make_project("plain-static")
        original_write = integration_module._write_atomic_cas
        calls = 0

        def mutate_then_write(target: Path, before: bytes | None, content: bytes) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                (root / "new.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
            original_write(target, before, content)

        with mock.patch.object(integration_module, "_write_atomic_cas", side_effect=mutate_then_write):
            with self.assertRaisesRegex(ValueError, "HTML inventory changed"):
                integrate(root, [entry], True)
        self.assertFalse((root / ".harness/analytics-integration.json").exists())

    def test_manifest_versions_require_real_integers(self) -> None:
        """JSON true 不能借由 Python 的 bool/int 相等关系冒充 schema 版本。"""
        root, entry = self.make_project("plain-static")
        integrate(root, [entry], True)
        path = root / ".harness/analytics-integration.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        value["schemaVersion"] = True
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.assertEqual(inspect_integration(root)["status"], "invalid")
        with self.assertRaisesRegex(ValueError, "manifest is invalid"):
            integrate(root, [entry], False)

    def test_apply_fails_if_configuration_changes_after_planning(self) -> None:
        """profile/analytics 是只读 CAS 前置条件，不能写入旧运行时后仍返回 installed。"""
        root, entry = self.make_project("plain-static")
        config_path = root / ".harness/analytics.json"
        original_write = integration_module._write_atomic_cas
        calls = 0

        def mutate_then_write(target: Path, before: bytes | None, content: bytes) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                config_path.write_bytes(config_path.read_bytes() + b"\n")
            original_write(target, before, content)

        with mock.patch.object(integration_module, "_write_atomic_cas", side_effect=mutate_then_write):
            with self.assertRaisesRegex(ValueError, "changed during integration"):
                integrate(root, [entry], True)
        self.assertFalse((root / ".harness/analytics-integration.json").exists())

    def test_configuration_change_makes_manifest_stale_until_reinstalled(self) -> None:
        """配置原字节变化后旧清单可识别为 stale，重装更新快照和运行时。"""
        root, entry = self.make_project("plain-static")
        configure_analytics(root, enabled_config(), True)
        integrate(root, [entry], True)
        manifest_path = root / ".harness/analytics-integration.json"
        old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        configure_analytics(root, enabled_config("G-CHANGED9"), True)
        preview = integrate(root, [entry], False)
        self.assertEqual(preview["priorIntegration"], "stale")
        self.assertNotEqual(preview["analyticsSha256"], old_manifest["analyticsSha256"])
        self.assertEqual(json.loads(manifest_path.read_text(encoding="utf-8")), old_manifest)
        self.assertEqual(inspect_integration(root)["status"], "stale")
        integrate(root, [entry], True)
        current = json.loads(manifest_path.read_text(encoding="utf-8"))
        config_bytes = (root / ".harness/analytics.json").read_bytes()
        self.assertEqual(current["analyticsSha256"], hashlib.sha256(config_bytes).hexdigest())
        self.assertIn("G-CHANGED9", (root / "assets/harness/analytics.js").read_text(encoding="utf-8"))
        self.assertEqual(inspect_integration(root)["status"], "current")

    def test_entry_scope_and_previous_entry_inventory_fail_closed(self) -> None:
        """入口必须显式、在方法范围内，且不能遗漏先前受管页面。"""
        root, first = self.make_project("plain-static")
        second = "index.html"
        (root / second).write_text("<html><head></head><body></body></html>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "at least one"):
            integrate(root, [], False)
        with self.assertRaisesRegex(ValueError, "existing regular HTML"):
            integrate(root, ["missing.html"], False)
        integrate(root, [first, second], True)
        with self.assertRaisesRegex(ValueError, "retain previously managed"):
            integrate(root, [first], False)

        hugo, _ = self.make_project("hugo")
        outside = hugo / "index.html"
        outside.write_text("<html><head></head></html>", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "under layouts"):
            integrate(hugo, ["index.html"], False)

    def test_command_line_defaults_to_preview_and_apply_is_explicit(self) -> None:
        """实际 CLI 不带 --apply 时零写入，带开关后才安装。"""
        root, entry = self.make_project("plain-static")
        command = [sys.executable, "-X", "utf8", "-B",
                   str(SOURCE / "scripts/integrate_analytics.py"),
                   "--project-root", str(root), "--entry", entry]
        before = self.files(root)
        preview = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["status"], "preview")
        self.assertEqual(self.files(root), before)
        applied = subprocess.run([*command, "--apply"], capture_output=True, text=True,
                                 encoding="utf-8", check=False)
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertEqual(json.loads(applied.stdout)["status"], "installed")
        self.assertEqual(inspect_integration(root)["status"], "current")

    def test_linked_entry_is_rejected_when_host_allows_symlink_creation(self) -> None:
        """入口链接不能把 marker 写入未明确选择的真实文件。"""
        root, entry = self.make_project("plain-static")
        linked = root / "linked.html"
        try:
            linked.symlink_to(root / entry)
        except OSError as exc:
            self.skipTest(f"host cannot create a test symlink: {exc}")
        with self.assertRaisesRegex(ValueError, "linked or reparse path"):
            integrate(root, ["linked.html"], False)


if __name__ == "__main__":
    unittest.main()
