"""覆盖分析运行时的多提供方失败、回滚与严格值域。"""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from analytics_runtime import render_runtime


def config(providers: list[dict], events: list[dict] | None = None) -> dict:
    return {
        "schemaVersion": 1,
        "enabled": True,
        "loadPolicy": "after-consent",
        "environments": ["production"],
        "productionOrigins": ["https://www.acme.cn"],
        "providers": providers,
        "events": events or [],
    }


class AnalyticsRuntimeFailureTests(unittest.TestCase):
    """用 Node 的隔离浏览器替身观察失败路径，不访问任何提供方。"""

    def setUp(self) -> None:
        self.node = shutil.which("node")
        if self.node is None:
            self.skipTest("node is unavailable for generated JavaScript behavior tests")
        self.sandbox = tempfile.TemporaryDirectory(prefix="analytics-failure-test-")
        self.addCleanup(self.sandbox.cleanup)

    def run_driver(self, configuration: dict, driver: str) -> None:
        path = Path(self.sandbox.name) / "analytics.js"
        path.write_bytes(render_runtime(configuration))
        result = subprocess.run([self.node, "-e", driver, str(path)], capture_output=True,
                                text=True, encoding="utf-8", check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "ok")

    def test_partial_custom_start_rolls_back_and_never_reinitializes(self) -> None:
        """后一个 adapter 初始化失败时，前面对象立即收到 false 且同页不再初始化。"""
        configuration = config([
            {"type": "custom", "adapterId": "first"},
            {"type": "custom", "adapterId": "second"},
        ])
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
const state = { firstConsent: [], secondConsent: [], firstInit: 0, secondInit: 0 };
const window = {
  location: { origin: "https://www.acme.cn" },
  HarnessAnalyticsAdapters: {
    first: {
      setConsent(value) { state.firstConsent.push(value); },
      initialize() { state.firstInit += 1; },
      track() {}
    },
    second: {
      setConsent(value) { state.secondConsent.push(value); },
      initialize() { state.secondInit += 1; throw new Error("failed"); },
      track() {}
    }
  }
};
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === false, "partial startup reported success");
check(String(state.firstConsent) === "true,false", "first adapter was not rolled back");
check(String(state.secondConsent) === "true,false", "failing adapter was not rolled back");
check(state.firstInit === 1 && state.secondInit === 1, "unexpected initialization count");
check(window.HarnessAnalytics.status().startupFailed === true, "startup failure was not recorded");
check(window.HarnessAnalytics.status().consentGranted === false, "local consent remained granted");
check(window.HarnessAnalytics.setConsent(true) === false, "same-page retry was accepted");
check(state.firstInit === 1 && state.secondInit === 1, "adapter was initialized twice");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)

    def test_consent_update_failure_is_isolated_and_requires_reload(self) -> None:
        """Google 更新抛错不会阻断 custom 撤回，未知状态下同页不能重新授权。"""
        configuration = config([
            {"type": "google-analytics", "measurementId": "G-ABCD1234"},
            {"type": "custom", "adapterId": "local"},
        ], [{"name": "cta_click", "parameters": ["cta_id"]}])
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
const consents = [];
const window = {
  location: { origin: "https://www.acme.cn" },
  HarnessAnalyticsAdapters: {
    local: { setConsent(v) { consents.push(v); }, initialize() {}, track() {} }
  }
};
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === true, "initial start failed");
window.gtag = function () { throw new Error("gtag update failed"); };
check(window.HarnessAnalytics.setConsent(false) === false, "failed withdrawal reported success");
check(String(consents) === "true,false", "custom withdrawal was blocked by Google");
check(window.HarnessAnalytics.status().consentGranted === false, "local withdrawal was lost");
check(window.HarnessAnalytics.status().startupFailed === true, "failed withdrawal did not lock restart");
check(window.HarnessAnalytics.setConsent(true) === false, "split regrant reported success");
check(String(consents) === "true,false", "adapter was regranted after an uncertain withdrawal");
check(window.HarnessAnalytics.status().consentGranted === false, "failed regrant opened local gate");
check(window.HarnessAnalytics.track("cta_click", { cta_id: "hero" }) === false,
      "track opened after a failed regrant");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)

    def test_remote_partial_start_denies_google_and_removes_inserted_script(self) -> None:
        """第二个远程 provider 插入失败时回滚第一个 provider 的本地授权与节点。"""
        configuration = config([
            {"type": "google-analytics", "measurementId": "G-ABCD1234"},
            {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
        ])
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
let appended = 0;
let removed = 0;
const window = { location: { origin: "https://www.acme.cn" } };
const document = {
  createElement() { return {}; },
  head: { appendChild(script) {
    appended += 1;
    script.parentNode = { removeChild() { removed += 1; } };
    if (appended === 2) throw new Error("append failed after insertion");
  } }
};
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === false, "partial remote start reported success");
check(window["ga-disable-G-ABCD1234"] === true, "Google was not disabled on rollback");
check(window.dataLayer.some(value => value[0] === "consent" && value[1] === "update"
      && value[2].analytics_storage === "denied"), "Google denied update was not queued");
check(removed === 2, "inserted scripts were not removed after an append exception");
check(window.HarnessAnalytics.status().startupFailed === true, "remote failure was not recorded");
check(window.HarnessAnalytics.status().consentGranted === false, "remote failure left consent open");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)

    def test_failed_script_removal_is_visible_and_retried(self) -> None:
        """脚本清理失败会保留节点、暴露状态，并在再次撤回时重试。"""
        configuration = config([
            {"type": "google-analytics", "measurementId": "G-ABCD1234"},
            {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
        ])
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
let appended = 0;
let allowRemoval = false;
let parentAttempts = 0;
let fallbackAttempts = 0;
let removed = 0;
const window = { location: { origin: "https://www.acme.cn" } };
const document = {
  createElement() {
    return {
      remove() {
        fallbackAttempts += 1;
        if (!allowRemoval) throw new Error("element removal blocked");
        removed += 1;
      }
    };
  },
  head: { appendChild(script) {
    appended += 1;
    script.parentNode = { removeChild() {
      parentAttempts += 1;
      throw new Error("parent removal blocked");
    } };
    if (appended === 2) throw new Error("append failed after insertion");
  } }
};
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === false, "partial startup reported success");
check(window.HarnessAnalytics.status().rollbackIncomplete === true,
      "failed script removal was hidden");
check(parentAttempts === 2 && fallbackAttempts === 2, "both removal paths were not attempted");
allowRemoval = true;
check(window.HarnessAnalytics.setConsent(false) === true, "explicit withdrawal retry failed");
check(removed === 2, "failed nodes were not retained for retry");
check(window.HarnessAnalytics.status().rollbackIncomplete === false,
      "successful removal retry did not clear rollback status");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)

    def test_event_values_baidu_requirement_adapter_results_and_name_conflict(self) -> None:
        """严格值域、百度必填、同步 adapter 契约和同名冲突都可观察。"""
        providers = [
            {"type": "google-analytics", "measurementId": "G-ABCD1234"},
            {"type": "baidu-analytics", "siteId": "0123456789abcdef0123456789abcdef"},
        ]
        events = [
            {"name": "cta_click", "parameters": ["cta_id"]},
            {"name": "page_view", "parameters": ["page_path"]},
        ]
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
function context(window) {
  return { window, document: { createElement() { return {}; }, head: { appendChild() {} } } };
}
const window = { location: { origin: "https://www.acme.cn" } };
vm.runInNewContext(source, context(window));
check(window.HarnessAnalytics.setConsent(true) === true, "provider start failed");
check(window.HarnessAnalytics.track("cta_click", { cta_id: "hero_1" }) === true,
      "stable identifier was rejected");
for (const value of ["https://acme.cn/lead", "alice@example.com", "a.b", "x".repeat(65)]) {
  check(window.HarnessAnalytics.track("cta_click", { cta_id: value }) === false,
        "unsafe ordinary value was accepted: " + value);
}
check(window.HarnessAnalytics.track("page_view", {}) === false, "Baidu page_path was optional");
for (const path of ["//host/path", "/a\\b", "/a\nb", "/lead/alice@example.com", "/中文"]) {
  check(window.HarnessAnalytics.track("page_view", { page_path: path }) === false,
        "unsafe path was accepted: " + path);
}
check(window.HarnessAnalytics.track("page_view", { page_path: "/products/item-1/" }) === true,
      "safe path was rejected");

const previous = { legacy: true };
const conflictWindow = { location: { origin: "https://www.acme.cn" }, HarnessAnalytics: previous };
vm.runInNewContext(source, context(conflictWindow));
check(conflictWindow.HarnessAnalytics === previous, "conflicting owner was overwritten");
check(conflictWindow.HarnessAnalyticsConflict.code === "managed-runtime-name-conflict",
      "name conflict was silent");

const validWindow = { location: { origin: "https://www.acme.cn" } };
vm.runInNewContext(source, context(validWindow));
const fake = {
  managedVersion: 1,
  configurationId: validWindow.HarnessAnalytics.configurationId,
  setConsent() {}, track() {}, status() {}, extra: true
};
const fakeWindow = { location: { origin: "https://www.acme.cn" }, HarnessAnalytics: fake };
vm.runInNewContext(source, context(fakeWindow));
check(fakeWindow.HarnessAnalyticsConflict.code === "managed-runtime-name-conflict",
      "extra API fields were accepted as the managed runtime");

const getterWindow = { location: { origin: "https://www.acme.cn" } };
Object.defineProperty(getterWindow, "HarnessAnalytics", { get() { throw new Error("blocked"); } });
vm.runInNewContext(source, context(getterWindow));
check(getterWindow.HarnessAnalyticsConflict.code === "managed-runtime-name-conflict",
      "throwing runtime getter prevented conflict diagnostics");

const duplicateWindow = { location: { origin: "https://www.acme.cn" } };
const duplicateContext = context(duplicateWindow);
vm.runInNewContext(source, duplicateContext);
const first = duplicateWindow.HarnessAnalytics;
vm.runInNewContext(source, duplicateContext);
check(duplicateWindow.HarnessAnalytics === first, "same loader was replaced");
check(typeof duplicateWindow.HarnessAnalyticsConflict === "undefined", "same loader reported conflict");
process.stdout.write("ok");
'''
        self.run_driver(config(providers, events), driver)

    def test_regrant_failure_rolls_back_and_event_parameters_are_snapshotted(self) -> None:
        """custom 重新授权失败会再发 false；事件只分发一次验证后的不可变快照。"""
        custom_configuration = config(
            [{"type": "custom", "adapterId": "local"}],
            [{"name": "cta_click", "parameters": ["cta_id"]}],
        )
        regrant_driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
const calls = [];
let grants = 0;
const adapter = {
  setConsent(value) {
    calls.push(value);
    if (value && ++grants === 2) return false;
  },
  initialize() {}, track() {}
};
const window = {
  location: { origin: "https://www.acme.cn" },
  HarnessAnalyticsAdapters: { local: adapter }
};
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === true, "initial grant failed");
check(window.HarnessAnalytics.setConsent(false) === true, "withdrawal failed");
check(window.HarnessAnalytics.setConsent(true) === false, "failing regrant reported success");
check(String(calls) === "true,false,true,false", "failing regrant was not compensated");
check(window.HarnessAnalytics.status().consentGranted === false, "failed regrant opened local gate");
process.stdout.write("ok");
'''
        self.run_driver(custom_configuration, regrant_driver)

        google_configuration = config(
            [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
            [{"name": "cta_click", "parameters": ["cta_id"]}],
        )
        snapshot_driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
const window = { location: { origin: "https://www.acme.cn" } };
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === true, "Google start failed");
const mutable = { cta_id: "hero" };
check(window.HarnessAnalytics.track("cta_click", mutable) === true, "safe event failed");
mutable.cta_id = "https://unsafe.example/path";
mutable.email = "alice@example.com";
const event = window.dataLayer.find(value => value[0] === "event" && value[1] === "cta_click");
check(event[2].cta_id === "hero" && typeof event[2].email === "undefined",
      "queued event retained caller's mutable object");
let reads = 0;
const accessor = {};
Object.defineProperty(accessor, "cta_id", {
  enumerable: true,
  get() { reads += 1; return reads === 1 ? "accessor_safe" : "https://unsafe.example"; }
});
check(window.HarnessAnalytics.track("cta_click", accessor) === true, "safe accessor snapshot failed");
check(reads === 1, "event getter was evaluated more than once");
const events = window.dataLayer.filter(value => value[0] === "event" && value[1] === "cta_click");
check(events[1][2].cta_id === "accessor_safe", "accessor snapshot was not preserved");
process.stdout.write("ok");
'''
        self.run_driver(google_configuration, snapshot_driver)

    def test_incomplete_startup_rollback_is_visible(self) -> None:
        """adapter 拒绝 false 时 status 暴露 rollbackIncomplete，并允许再次撤回重试。"""
        configuration = config([
            {"type": "custom", "adapterId": "first"},
            {"type": "custom", "adapterId": "second"},
        ])
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
let firstFalseCalls = 0;
const window = {
  location: { origin: "https://www.acme.cn" },
  HarnessAnalyticsAdapters: {
    first: {
      setConsent(value) { if (!value) { firstFalseCalls += 1; return false; } },
      initialize() {}, track() {}
    },
    second: {
      setConsent() {}, initialize() { throw new Error("failed"); }, track() {}
    }
  }
};
const document = { createElement() { return {}; }, head: { appendChild() {} } };
vm.runInNewContext(source, { window, document });
check(window.HarnessAnalytics.setConsent(true) === false, "startup unexpectedly succeeded");
check(window.HarnessAnalytics.status().rollbackIncomplete === true,
      "incomplete rollback was hidden");
check(firstFalseCalls === 1, "initial rollback was not attempted");
check(window.HarnessAnalytics.setConsent(false) === false, "failed rollback retry reported success");
check(firstFalseCalls === 2, "explicit withdrawal did not retry the rollback");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)

    def test_custom_false_and_thenable_results_fail_closed(self) -> None:
        """adapter 的 false/Promise 不能被当作同步完成或成功分发。"""
        configuration = config(
            [{"type": "custom", "adapterId": "local"}],
            [{"name": "cta_click", "parameters": ["cta_id"]}],
        )
        driver = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
function check(value, message) { if (!value) throw new Error(message); }
function run(adapter) {
  const window = {
    location: { origin: "https://www.acme.cn" },
    HarnessAnalyticsAdapters: { local: adapter }
  };
  const document = { createElement() { return {}; }, head: { appendChild() {} } };
  vm.runInNewContext(source, { window, document });
  return window.HarnessAnalytics;
}
const falseInit = run({ setConsent() {}, initialize() { return false; }, track() {} });
check(falseInit.setConsent(true) === false, "false initialize was accepted");
check(falseInit.status().startupFailed === true, "false initialize did not fail startup");
const asyncInit = run({ setConsent() {}, initialize() { return Promise.resolve(); }, track() {} });
check(asyncInit.setConsent(true) === false, "thenable initialize was accepted");
let declaredAsyncCalls = 0;
const declaredAsync = run({
  setConsent() {},
  async initialize() { declaredAsyncCalls += 1; },
  track() {}
});
check(declaredAsync.setConsent(true) === false, "declared async initialize was accepted");
check(declaredAsyncCalls === 0, "declared async initialize ran before rejection");
let generatorCalls = 0;
const generatorAdapter = run({
  *setConsent() { generatorCalls += 1; },
  initialize() {},
  track() {}
});
check(generatorAdapter.setConsent(true) === false, "generator adapter was accepted");
check(generatorCalls === 0, "generator adapter ran before rejection");
let asyncGeneratorCalls = 0;
const asyncGeneratorAdapter = run({
  setConsent() {},
  async *initialize() { asyncGeneratorCalls += 1; },
  track() {}
});
check(asyncGeneratorAdapter.setConsent(true) === false, "async generator adapter was accepted");
check(asyncGeneratorCalls === 0, "async generator adapter ran before rejection");
const falseTrack = run({ setConsent() {}, initialize() {}, track() { return false; } });
check(falseTrack.setConsent(true) === true, "valid sync adapter failed to start");
check(falseTrack.track("cta_click", { cta_id: "hero" }) === false,
      "false track result was counted as dispatched");
const asyncTrack = run({ setConsent() {}, initialize() {}, track() { return Promise.resolve(); } });
check(asyncTrack.setConsent(true) === true, "async-track adapter failed before track");
check(asyncTrack.track("cta_click", { cta_id: "hero" }) === false,
      "thenable track result was counted as dispatched");
process.stdout.write("ok");
'''
        self.run_driver(configuration, driver)


if __name__ == "__main__":
    unittest.main()
