import test from 'node:test';
import vm from 'node:vm';
import { check } from '../scripts/io.mjs';
import { renderRuntime } from '../scripts/analytics_runtime.mjs';
import { readFileSync } from 'node:fs';

function example(vendor, provider) {
  const config = JSON.parse(readFileSync(new URL('../templates/analytics.' + vendor + '.example.json', import.meta.url)));
  return { ...config, productionOrigins: ['https://www.acme.cn'], providers: [provider] };
}

function browser(source) {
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
  return { createPage, views, counts };
}

test("立即批准每文档一次；已保存选择仍由同意组件在新文档恢复。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"immediate-approved","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const first = createPage();
  counts(first, {google: 1, baidu: 1, custom: 1});
  first.api.setConsent(true);
  vm.runInContext(source, first.context);
  counts(first, {google: 1, baidu: 1, custom: 1});
  const nextDocument = createPage("https://www.acme.cn", "/articles/second/");
  counts(nextDocument, {google: 1, baidu: 1, custom: 1});
  check(views(nextDocument).baidu[0][1] === "/articles/second/", "new document reused old path");
});

test("立即批准每文档一次；已保存选择仍由同意组件在新文档恢复。 (2)", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const first = createPage();
  first.api.setConsent(true);
  const nextDocument = createPage("https://www.acme.cn", "/articles/second/");
  counts(nextDocument, {google: 0, baidu: 0, custom: 0});
  nextDocument.api.setConsent(true); // 项目同意组件恢复已有的真实允许选择。
  counts(nextDocument, {google: 1, baidu: 1, custom: 1});
});

test("替换示例占位值后无需补事件，允许才记录且重复加载不增加 PV。", () => {
  const source = renderRuntime(example('google', {"type":"google-analytics","measurementId":"G-ABCD1234"})).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage();
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.state.nodes.length === 0, "script inserted before consent");
  check(page.api.setConsent(false) === true, "initial rejection failed");
  check(page.state.nodes.length === 0, "script inserted after rejection");
  check(page.api.setConsent(true) === true, "first grant failed");
  const expected = {"google": 1, "baidu": 0, "custom": 0};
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
});

test("替换示例占位值后无需补事件，允许才记录且重复加载不增加 PV。 (2)", () => {
  const source = renderRuntime(example('baidu', {"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"})).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage();
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.state.nodes.length === 0, "script inserted before consent");
  check(page.api.setConsent(false) === true, "initial rejection failed");
  check(page.state.nodes.length === 0, "script inserted after rejection");
  check(page.api.setConsent(true) === true, "first grant failed");
  const expected = {"google": 0, "baidu": 1, "custom": 0};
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
});

test("同一首屏正确分发到三类提供方，Google 不回退完整 URL/来源/标题。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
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
});

test("默认关闭、非正式域名与未批准 page_view 均不发送自动或手动 PV。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":false,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":[],
    "providers":[],
    "events":[]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage();
  check(!page.api.setConsent(true), "disabled analytics granted");
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.state.nodes.length === 0, "disabled provider script inserted");
});

test("默认关闭、非正式域名与未批准 page_view 均不发送自动或手动 PV。 (2)", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage("http://localhost:8000");
  check(!page.api.setConsent(true), "preview origin granted");
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.state.nodes.length === 0, "preview provider script inserted");
});

test("默认关闭、非正式域名与未批准 page_view 均不发送自动或手动 PV。 (3)", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"cta_click","parameters":["cta_id"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage();
  check(page.api.setConsent(true), "CTA-only grant failed");
  check(!page.api.track("page_view", {page_path: "/articles/first/"}), "unlisted page view accepted");
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.api.track("cta_click", {cta_id: "contact"}), "CTA-only contract regressed");
});

test("默认关闭、非正式域名与未批准 page_view 均不发送自动或手动 PV。 (4)", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"}],
    "events":[{"name":"page_view","parameters":[]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  const page = createPage();
  check(page.api.setConsent(true), "path-less Google grant failed");
  counts(page, {google: 0, baidu: 0, custom: 0});
  check(page.api.track("page_view", {}), "existing manual Google contract regressed");
  counts(page, {google: 1, baidu: 0, custom: 0});
});

test("启动未完成无首屏；适配器同步重入分发不能重复计数。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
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
});

test("含编码、敏感分隔符或非路径的 pathname 保持零自动 PV。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
  for (const path of ["/user%40private", "/user@private", "/a?private", "/a#private",
                      "//other-host", "/../private", undefined]) {
    const page = createPage("https://www.acme.cn", path);
    if (path === undefined) delete page.window.location.pathname;
    check(page.api.setConsent(true), "grant unexpectedly failed");
    counts(page, {google: 0, baidu: 0, custom: 0});
  }
});

test("相同路径连续去重，往返导航计数；撤回期间不缓存或补发访问。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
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
});

test("浏览器常见的带参数地址只使用 pathname，保留SDK另行验收边界。", () => {
  const source = renderRuntime({"schemaVersion":1,"enabled":true,"loadPolicy":"after-consent","environments":["production"],"productionOrigins":["https://www.acme.cn"],
    "providers":[{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local"}],
    "events":[{"name":"page_view","parameters":["page_path"]}]}).toString('utf8');
  const { createPage, views, counts } = browser(source);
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
});
