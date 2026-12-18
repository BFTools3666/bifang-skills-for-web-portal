import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { check } from '../scripts/io.mjs';
import { configure } from '../scripts/configure_analytics.mjs';
import { end, inspectIntegration, integrate, markerBlock, start, updateEntry } from '../scripts/integrate_analytics.mjs';
import { analytics, json, read, run as command, site, symlink, write } from './helpers.mjs';

const index = 'index.html', script = 'assets/harness/analytics.js', manifest = '.harness/analytics-integration.json';
const html = '<!doctype html><html><head><title>原文</title></head><body>正文</body></html>';
function fixture(t, config) {
  const root = site(t);
  write(root, index, html);
  if (config) configure(root, config, true);
  return root;
}

test('静态接入只改计划内的文件，默认关闭且重复执行幂等', t => {
  const root = fixture(t);
  const preview = JSON.parse(command(root, 'integrate_analytics', ['--entry', index]));
  assert.deepEqual(preview.changes, [script, index, manifest]);
  assert.equal(inspectIntegration(root).status, 'not-installed');
  assert.equal(read(root, index), html);
  assert.equal(JSON.parse(command(root, 'integrate_analytics', ['--entry', index, '--apply'])).status, 'installed');
  assert.deepEqual(integrate(root, [index], true).changes, []);
  assert.doesNotMatch(read(root, script), /googletagmanager|hm\.baidu|G-ABC/);
  assert.equal(inspectIntegration(root).status, 'current');
  configure(root, analytics, true);
  assert.equal(inspectIntegration(root).status, 'stale');
  assert.deepEqual(integrate(root, [index], true).changes, [script, manifest]);
  assert.match(read(root, script), /G-ABC123/);
  write(root, script, 'changed');
  assert.equal(inspectIntegration(root).status, 'invalid');
});

test('Hugo 只接受 layouts 并保留 relURL 表达式', t => {
  const root = site(t, { method: 'hugo' }), name = 'layouts/_default/baseof.html';
  write(root, name, html);
  write(root, index, html);
  assert.throws(() => integrate(root, [index]), /layouts/);
  assert.equal(integrate(root, [name], true).managedScript, 'static/harness/analytics.js');
  assert.match(read(root, name), /\{\{ "harness\/analytics.js" \| relURL \}\}/);
  assert.equal(read(root, index), html);
});

for (const bad of [start, end, end + start, start + start + end, start + end + end,
  '<!-- ' + start + end + ' -->', ...['template', 'noscript', 'script', 'style', 'textarea', 'title'].map(tag => '<' + tag + '>' + start + end + '</' + tag + '>')]) {
  test('拒绝错误标记 ' + bad, () => assert.throws(() => updateEntry(Buffer.from('<head>' + bad + '</head>'), index, 'plain-static')));
}
test('标记外字节、BOM 与 CRLF 保留，不能移出 head', () => {
  const prefix = '\ufeff<head>\r\n中文', suffix = '\r\n</head>tail';
  const raw = Buffer.from(prefix + start + 'old' + end + suffix);
  assert.equal(updateEntry(raw, 'a/b.html', 'plain-static').toString(),
    prefix + markerBlock('a/b.html', 'plain-static', '\r\n') + suffix);
  for (const value of [html + start + end, html + html, '</head><head>', 'no head']) {
    assert.throws(() => updateEntry(Buffer.from(value), index, 'plain-static'));
  }
});

test('静态新增、复制、篡改、移动和删除页面须保持清单与实际页面一致', t => {
  const root = fixture(t), copy = 'en/docs/post.html';
  for (const name of ['public', 'docs', 'tests', 'dist', 'examples', 'pages/node_modules/pkg']) write(root, name + '/x.html', html);
  integrate(root, [index], true);
  write(root, copy, html);
  assert.equal(inspectIntegration(root).status, 'invalid');
  assert.throws(() => integrate(root, [index], true), /cover all/);
  const original = read(root, index);
  write(root, copy, original.replace('analytics.js', 'untrusted.js'));
  assert.throws(() => integrate(root, [index, copy], true), /unowned/);
  write(root, copy, original);
  assert.deepEqual(integrate(root, [copy, index], true).adoptedCopiedEntries, [copy]);
  assert.ok(read(root, copy).includes('../../assets/harness/analytics.js'));
  assert.throws(() => integrate(root, [copy], true), /retain/);
  fs.unlinkSync(path.join(root, index));
  assert.deepEqual(integrate(root, [copy], true).removedEntries, [index]);
  fs.renameSync(path.join(root, copy), path.join(root, index));
  assert.deepEqual(integrate(root, [index], true).adoptedCopiedEntries, [index]);
});

test('首次安装不得接管同名业务脚本或未授权标记', t => {
  const root = fixture(t);
  write(root, script, 'keep');
  assert.throws(() => integrate(root, [index], true), /refusing/);
  assert.equal(read(root, script), 'keep');
  fs.unlinkSync(path.join(root, script));
  write(root, index, '<head>' + markerBlock(index, 'plain-static') + '</head>');
  assert.throws(() => integrate(root, [index], true), /unowned/);
});

test('重复、链接、工程文件及越界路径不能作为入口', t => {
  const root = fixture(t);
  write(root, 'docs/other.html', html);
  for (const entries of [[], [index, './index.html'], ['docs/other.html'], ['/tmp/file.html'], ['../file.html'], ['missing.html']]) {
    assert.throws(() => integrate(root, entries));
  }
  fs.linkSync(path.join(root, index), path.join(root, 'hard.html'));
  assert.throws(() => integrate(root, [index, 'hard.html']), /physical/);
  if (symlink(t, path.join(root, index), path.join(root, 'link.html'))) assert.throws(() => integrate(root, ['link.html']), /linked/);
});

test('清单版本和已登记页面严格核验', t => {
  const root = fixture(t);
  integrate(root, [index], true);
  const before = json(root, manifest);
  for (const change of [{ markerVersion: true }, { schemaVersion: true }, { entries: [] }, { entries: [index, index] }, { extra: 1 }]) {
    write(root, manifest, { ...before, ...change });
    assert.equal(inspectIntegration(root).status, 'invalid');
    assert.throws(() => integrate(root, [index], true), /invalid/);
  }
  write(root, manifest, before);
  write(root, index, html);
  assert.equal(inspectIntegration(root).status, 'invalid');
});

for (const name of ['new.html', '.harness/analytics.json']) test('安装期间输入变动须被发现 ' + name, t => {
  const root = fixture(t);
  const link = fs.linkSync;
  t.mock.method(fs, 'linkSync', (from, to) => {
    link(from, to);
    if (to === path.join(root, script)) write(root, name, 'changed');
  });
  assert.throws(() => integrate(root, [index], true), /changed during/);
  assert.notEqual(inspectIntegration(root).status, 'current');
});

test("实际安装脚本验证同意、来源、事件参数和自定义适配器", t => {
  const root = fixture(t, { ...analytics, providers: [{"type":"google-analytics","measurementId":"G-ABCD1234"},{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"},{"type":"custom","adapterId":"local-adapter"}],
    events: [{ name: 'cta_click', parameters: ['cta_id', 'page_id'] }] });
  integrate(root, [index], true);
  const source = read(root, script);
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
});

test("百度首屏使用 PV 命令并拒绝非法路径", t => {
  const root = fixture(t, { ...analytics, providers: [{"type":"baidu-analytics","siteId":"0123456789abcdef0123456789abcdef"}] });
  integrate(root, [index], true);
  const source = read(root, script);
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
});
