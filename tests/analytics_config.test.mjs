import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT } from '../scripts/io.mjs';
import { initialAnalytics, normalizeAnalytics, origin } from '../scripts/analytics_config.mjs';
import { configure } from '../scripts/configure_analytics.mjs';
import { analytics, json, read, run, site, write } from './helpers.mjs';

const baidu = { type: 'baidu-analytics', siteId: 'A'.repeat(32) }, custom = { type: 'custom', adapterId: 'approved' };
const file = '.harness/analytics.json';

test('初始关闭，支持同时配置多家提供方', () => {
  assert.equal(initialAnalytics().enabled, false);
  const config = normalizeAnalytics({ ...analytics, providers: [...analytics.providers, baidu, custom] });
  assert.equal(config.providers[1].siteId, 'a'.repeat(32));
  assert.throws(() => configure(ROOT, config, true), /downstream/);
  for (const vendor of ['baidu', 'google']) assert.throws(() => normalizeAnalytics(json(ROOT, 'templates/analytics.' + vendor + '.example.json')));
});

for (const change of [{ providers: [] }, { providers: [custom, custom] }, { providers: [baidu, baidu] },
  { providers: [...analytics.providers, ...analytics.providers] }, { providers: [{ ...custom, script: 'code' }] },
  { providers: [{ ...baidu, siteId: '1' }] }, { providers: [{ type: 'google-analytics', measurementId: 'UA-OLD' }] },
  { providers: [baidu], events: [{ name: 'page_view', parameters: [] }] }, { enabled: 1 }, { environments: ['preview'] },
  { loadPolicy: 'immediate' }, { events: [...analytics.events, ...analytics.events] }, { events: [{ name: 'lead', parameters: [] }] },
  { events: [{ name: 'cta_click', parameters: ['email'] }] }, { events: [{ name: 'cta_click', parameters: ['page_path'] }] },
  { productionOrigins: [] }, { productionOrigins: ['https://www.acme.cn', 'https://WWW.Acme.cn:443/'] }, { snippet: '<script>' }]) {
  test('拒绝分析配置 ' + JSON.stringify(change), () => assert.throws(() => normalizeAnalytics({ ...analytics, ...change })));
}

for (const host of ['localhost', 'metrics.localhost', 'intranet', 'service.local', 'service.test', 'service.invalid', 'service.example',
  'example.com', 'metrics.example.net', 'example.org', '10.0.0.1', '127.0.0.1', '169.254.1.1', '192.0.2.1', '203.0.113.1',
  '100.64.0.1', '240.0.0.1', '0.0.0.0', '[::1]', '[fe80::1]', '[2001:db8::1]', '[::]', '[2606:4700:4700::1111%25eth0]',
  '999.999.999.999', '*.acme.cn', 'bad_host.acme.cn', '例子.acme.cn', 'www.acme.cn:0', 'www.acme.cn:65536',
  'a@www.acme.cn', 'www.acme.cn/a', 'www.acme.cn?x', '127.1', '[::ffff:127.0.0.1]']) {
  test('拒绝非生产来源 ' + host, () => assert.throws(() => origin('https://' + host)));
}

test('生产来源归一化无需联网', () => {
  assert.throws(() => origin('http://acme.cn'));
  assert.equal(origin('https://WWW.ACME.CN:443/'), 'https://www.acme.cn');
  for (const host of ['8.8.8.8', '[2606:4700:4700::1111]:8443', 'unresolved.acme.cn']) assert.equal(origin('https://' + host), 'https://' + host);
});

test('配置预览不写入，损坏或缺失可以修复，保留自定义技能', t => {
  const root = site(t);
  write(root, '.agents/skills/custom/SKILL.md', 'keep');
  const original = read(root, file);
  assert.equal(configure(root, analytics).runtimeModified, false);
  assert.throws(() => configure(root, { ...analytics, providers: [baidu, baidu] }, true));
  assert.equal(read(root, file), original);
  for (const bad of ['{', '{"enabled":null}', null]) {
    if (bad === null) fs.unlinkSync(path.join(root, file));
    else write(root, file, bad);
    assert.equal(configure(root, analytics).status, 'preview');
    assert.equal(configure(root, analytics, true).eventsSentByCommand, false);
    assert.deepEqual(json(root, file), analytics);
  }
  const config = write(root, 'new.json', { ...analytics, providers: [baidu] });
  assert.equal(JSON.parse(run(root, 'configure_analytics', ['--config', config, '--apply'])).analyticsConfig.providers[0].siteId, 'a'.repeat(32));
});
