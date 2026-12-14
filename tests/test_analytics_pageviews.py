"""覆盖自动首屏统计、同意恢复、路径隐私与多提供方的去重边界。"""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from analytics_config import initial_analytics
from analytics_runtime import render_runtime


PROVIDERS = [
    {"type": "google-analytics", "measurementId": "G-ABCD1234"},
    {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
    {"type": "custom", "adapterId": "local"},
]


def configuration() -> dict:
    """使用真实契约形状，网络由 Node 沙箱完全隔离。"""
    return {
        "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
        "environments": ["production"], "productionOrigins": ["https://www.acme.cn"],
        "providers": copy.deepcopy(PROVIDERS),
        "events": [{"name": "page_view", "parameters": ["page_path"]}],
    }


DRIVER = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
function createPage(origin = "https://www.acme.cn", pathname = "/articles/first/") {
  const state = { nodes: [], customEvents: [], customConsents: [] };
  const location = { origin, pathname };
  // 这些原始字段不可用于默认事件，即使 SDK 本身的网络行为另需真实验收。
  for (const key of ["href", "search", "hash"]) {
    Object.defineProperty(location, key, { get() { throw new Error("raw URL read: " + key); } });
  }
  const window = { location, HarnessAnalyticsAdapters: {
    local: {
      setConsent(value) { state.customConsents.push(value); },
      initialize() {},
      track(name, parameters) { state.customEvents.push([name, parameters]); }
    }
  } };
  const head = {
    appendChild(node) { node.parentNode = head; state.nodes.push(node); },
    removeChild(node) { state.nodes.splice(state.nodes.indexOf(node), 1); node.parentNode = null; }
  };
  const document = { createElement() { return {}; }, head };
  for (const key of ["referrer", "title"]) {
    Object.defineProperty(document, key, { get() { throw new Error("raw document read: " + key); } });
  }
  const context = vm.createContext({ window, document });
  const page = { window, state, context, document };
  vm.runInContext(source, context);
  page.api = window.HarnessAnalytics;
  return page;
}
function views(page) {
  return {
    google: (page.window.dataLayer || []).filter(item => item[0] === "event" && item[1] === "page_view"),
    baidu: (page.window._hmt || []).filter(item => item[0] === "_trackPageview"),
    custom: page.state.customEvents.filter(item => item[0] === "page_view")
  };
}
function counts(page, expected) {
  const actual = views(page);
  for (const provider of ["google", "baidu", "custom"]) {
    check(actual[provider].length === expected[provider],
      provider + " views: " + actual[provider].length + " != " + expected[provider]);
  }
}
'''


class AnalyticsPageviewTests(unittest.TestCase):
    """只执行生成脚本的行为，不以队列接受冒充第三方送达。"""

    def setUp(self) -> None:
        self.node = shutil.which("node")
        if self.node is None:
            self.skipTest("node is unavailable for generated JavaScript behavior tests")
        self.sandbox = tempfile.TemporaryDirectory(prefix="analytics-pageviews-test-")
        self.addCleanup(self.sandbox.cleanup)

    def run_driver(self, value: dict, assertions: str) -> None:
        path = Path(self.sandbox.name) / "analytics.js"
        path.write_bytes(render_runtime(value))
        result = subprocess.run(
            [self.node, "-e", DRIVER + assertions + '\nprocess.stdout.write("ok");', str(path)],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "ok")

    def test_both_quick_start_examples_record_one_page_after_consent(self) -> None:
        """替换示例占位值后无需补事件，允许才记录且重复加载不增加 PV。"""
        for vendor in ("google", "baidu"):
            with self.subTest(vendor=vendor):
                value = json.loads(
                    (SOURCE / "templates" / f"analytics.{vendor}.example.json").read_text(
                        encoding="utf-8"))
                value["productionOrigins"] = ["https://www.acme.cn"]
                value["providers"] = [copy.deepcopy(PROVIDERS[0 if vendor == "google" else 1])]
                expected = {"google": int(vendor == "google"),
                            "baidu": int(vendor == "baidu"), "custom": 0}
                self.run_driver(value, r'''
const page = createPage();
counts(page, {google: 0, baidu: 0, custom: 0});
check(page.state.nodes.length === 0, "script inserted before consent");
check(page.api.setConsent(false) === true, "initial rejection failed");
check(page.state.nodes.length === 0, "script inserted after rejection");
check(page.api.setConsent(true) === true, "first grant failed");
const expected = ''' + json.dumps(expected) + r''';
counts(page, expected);
check(page.state.nodes.length === 1, "provider did not insert exactly once");
check(page.api.setConsent(true) === true, "repeated grant failed");
vm.runInContext(source, page.context);
check(page.window.HarnessAnalytics === page.api, "duplicate loader replaced API");
check(page.window.HarnessAnalyticsConflict === undefined, "same loader caused conflict");
counts(page, expected);
check(page.state.nodes.length === 1, "duplicate loader inserted another provider");
check(page.api.track("page_view", {page_path: "/articles/first/"}) === false,
      "manual initial view duplicated automatic view");
counts(page, expected);
''')

    def test_cross_provider_mapping_uses_only_clean_path(self) -> None:
        """同一首屏正确分发到三类提供方，Google 不回退完整 URL/来源/标题。"""
        self.run_driver(configuration(), r'''
const page = createPage();
check(page.api.setConsent(true), "grant failed");
counts(page, {google: 1, baidu: 1, custom: 1});
const sent = views(page);
const google = sent.google[0][2];
check(google.page_path === "/articles/first/", "Google page path mismatch");
check(google.page_location === "https://www.acme.cn/articles/first/", "unsafe Google location");
check(google.page_referrer === "" && google.page_title === "", "Google defaults not suppressed");
const config = page.window.dataLayer.find(item => item[0] === "config")[2];
check(config.send_page_view === false, "Google automatic pageview enabled");
check(config.page_location === "https://www.acme.cn/articles/first/" &&
      config.page_referrer === "" && config.page_title === "", "unsafe Google config defaults");
check(sent.baidu[0][1] === "/articles/first/", "Baidu did not use path-only PV");
check(page.window._hmt[0][0] === "_setAutoPageview" && page.window._hmt[0][1] === false,
      "Baidu automatic pageview not disabled first");
check(Object.keys(sent.custom[0][1]).join(",") === "page_path",
      "provider-specific fields leaked to custom adapter");
''')

    def test_approved_start_and_restored_consent_are_per_document(self) -> None:
        """立即批准每文档一次；已保存选择仍由同意组件在新文档恢复。"""
        value = configuration()
        value["loadPolicy"] = "immediate-approved"
        self.run_driver(value, r'''
const first = createPage();
counts(first, {google: 1, baidu: 1, custom: 1});
first.api.setConsent(true);
vm.runInContext(source, first.context);
counts(first, {google: 1, baidu: 1, custom: 1});
const nextDocument = createPage("https://www.acme.cn", "/articles/second/");
counts(nextDocument, {google: 1, baidu: 1, custom: 1});
check(views(nextDocument).baidu[0][1] === "/articles/second/", "new document reused old path");
''')
        self.run_driver(configuration(), r'''
const first = createPage();
first.api.setConsent(true);
const nextDocument = createPage("https://www.acme.cn", "/articles/second/");
counts(nextDocument, {google: 0, baidu: 0, custom: 0});
nextDocument.api.setConsent(true); // 项目同意组件恢复已有的真实允许选择。
counts(nextDocument, {google: 1, baidu: 1, custom: 1});
''')

    def test_manual_navigation_deduplicates_and_never_replays_withdrawn_views(self) -> None:
        """相同路径连续去重，往返导航计数；撤回期间不缓存或补发访问。"""
        self.run_driver(configuration(), r'''
const page = createPage();
page.api.setConsent(true);
check(page.api.track("page_view", {page_path: "/articles/second/"}), "navigation failed");
check(!page.api.track("page_view", {page_path: "/articles/second/"}), "navigation duplicated");
check(page.api.track("page_view", {page_path: "/articles/first/"}), "return navigation lost");
counts(page, {google: 3, baidu: 3, custom: 3});
page.api.setConsent(false);
page.window.location.pathname = "/articles/third/";
check(!page.api.track("page_view", {page_path: "/articles/third/"}), "withdrawn view accepted");
counts(page, {google: 3, baidu: 3, custom: 3});
check(page.api.setConsent(true), "regrant failed");
counts(page, {google: 3, baidu: 3, custom: 3});
check(page.api.track("page_view", {page_path: "/articles/third/"}), "explicit post-grant view lost");
for (const path of ["/articles/third/?email=private", "/articles/third/#secret",
                    "/user%40private", "//elsewhere", "/../private"]) {
  check(!page.api.track("page_view", {page_path: path}), "unsafe manual path accepted: " + path);
}
counts(page, {google: 4, baidu: 4, custom: 4});
''')

    def test_disabled_preview_and_missing_allowlist_never_record_views(self) -> None:
        """默认关闭、非正式域名与未批准 page_view 均不发送自动或手动 PV。"""
        disabled = initial_analytics()
        self.run_driver(disabled, r'''
const page = createPage();
check(!page.api.setConsent(true), "disabled analytics granted");
counts(page, {google: 0, baidu: 0, custom: 0});
check(page.state.nodes.length === 0, "disabled provider script inserted");
''')
        self.run_driver(configuration(), r'''
const page = createPage("http://localhost:8000");
check(!page.api.setConsent(true), "preview origin granted");
counts(page, {google: 0, baidu: 0, custom: 0});
check(page.state.nodes.length === 0, "preview provider script inserted");
''')
        value = configuration()
        value["events"] = [{"name": "cta_click", "parameters": ["cta_id"]}]
        self.run_driver(value, r'''
const page = createPage();
check(page.api.setConsent(true), "CTA-only grant failed");
check(!page.api.track("page_view", {page_path: "/articles/first/"}), "unlisted page view accepted");
counts(page, {google: 0, baidu: 0, custom: 0});
check(page.api.track("cta_click", {cta_id: "contact"}), "CTA-only contract regressed");
''')
        value["providers"] = [PROVIDERS[0]]
        value["events"] = [{"name": "page_view", "parameters": []}]
        self.run_driver(value, r'''
const page = createPage();
check(page.api.setConsent(true), "path-less Google grant failed");
counts(page, {google: 0, baidu: 0, custom: 0});
check(page.api.track("page_view", {}), "existing manual Google contract regressed");
counts(page, {google: 1, baidu: 0, custom: 0});
''')

    def test_invalid_current_path_is_not_automatically_normalized_into_a_view(self) -> None:
        """含编码、敏感分隔符或非路径的 pathname 保持零自动 PV。"""
        self.run_driver(configuration(), r'''
for (const path of ["/user%40private", "/user@private", "/a?private", "/a#private",
                    "//other-host", "/../private", undefined]) {
  const page = createPage("https://www.acme.cn", path);
  if (path === undefined) delete page.window.location.pathname;
  check(page.api.setConsent(true), "grant unexpectedly failed");
  counts(page, {google: 0, baidu: 0, custom: 0});
}
''')

    def test_failed_startup_and_reentrant_adapter_do_not_duplicate_pageviews(self) -> None:
        """启动未完成无首屏；适配器同步重入分发不能重复计数。"""
        self.run_driver(configuration(), r'''
const failed = createPage();
failed.window.HarnessAnalyticsAdapters.local.initialize = function () { throw new Error("offline"); };
check(!failed.api.setConsent(true), "failed initialization granted");
counts(failed, {google: 0, baidu: 0, custom: 0});
const page = createPage();
const adapter = page.window.HarnessAnalyticsAdapters.local;
const original = adapter.track;
adapter.track = function (name, parameters) {
  check(!page.api.track(name, parameters), "reentrant pageview dispatched twice");
  original(name, parameters);
};
check(page.api.setConsent(true), "reentrant safe initialization failed");
counts(page, {google: 1, baidu: 1, custom: 1});
''')

    def test_query_and_fragment_are_not_copied_into_any_managed_payload(self) -> None:
        """浏览器常见的带参数地址只使用 pathname，保留SDK另行验收边界。"""
        self.run_driver(configuration(), r'''
const page = createPage();
const replacement = {
  origin: "https://www.acme.cn", pathname: "/articles/first/",
  href: "https://www.acme.cn/articles/first/?email=private#token",
  search: "?email=private", hash: "#token"
};
page.window.location = replacement;
check(page.api.setConsent(true), "grant with URL parameters failed");
counts(page, {google: 1, baidu: 1, custom: 1});
const payload = JSON.stringify([page.window.dataLayer, page.window._hmt, page.state.customEvents]);
check(!payload.includes("private") && !payload.includes("token") && !payload.includes("?email"),
      "raw query or fragment entered a managed payload");
''')


if __name__ == "__main__":
    unittest.main()
