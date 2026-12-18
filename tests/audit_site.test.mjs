import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, sha256 } from '../scripts/io.mjs';
import { audit } from '../scripts/audit_site.mjs';
import { parseSystemOutputs, parsePageFamilies, parseContentReadiness, parseRuntime } from '../scripts/audit_records.mjs';
import { configure } from '../scripts/configure_analytics.mjs';
import { integrate } from '../scripts/integrate_analytics.mjs';
import { analytics, read, run, site, write } from './helpers.mjs';
import { bind, choices, fixture, implemented, manifest, outputs, readiness, record, runtime } from './block_review_fixture.mjs';

test('工程检查、配置、内容和实现依次核验，CLI 返回实际达到阶段', t => {
  assert.equal(audit(ROOT, 'configured').status, 'failed');
  const root = site(t);
  assert.equal(audit(root, 'configured').reachedStage, null);
  write(root, 'docs/site/brief.md', read(root, 'templates/brief.md'));
  assert.equal(audit(root, 'configured').status, 'failed');
  write(root, 'docs/site/brief.md', 'real brief');
  assert.equal(audit(root, 'configured').status, 'passed');
  assert.equal(JSON.parse(run(root, 'audit_site', ['--stage', 'implemented'], 1)).reachedStage, 'configured');
  const current = implemented(t).root;
  assert.equal(audit(current, 'implemented').status, 'passed');
  for (const [file, reached] of [['index.html', 'content'], ['docs/site/runtime.md', 'content'], ['docs/site/design.md', 'content'],
    ['docs/site/content.md', 'configured'], ['docs/site/structure.md', 'configured']]) {
    const value = read(current, file);
    write(current, file, ' ');
    assert.equal(audit(current, 'implemented').reachedStage, reached);
    write(current, file, value);
  }
});
test('Hugo 配置文件与实际方法绑定', t => {
  const { root } = implemented(t, null, { method: 'hugo' });
  assert.equal(audit(root, 'implemented').status, 'failed');
  write(root, 'config/_default/hugo.toml', 'title="Test"');
  assert.equal(audit(root, 'implemented').status, 'passed');
});
test('默认系统输出由页面结构决定，明确选择允许覆盖', () => {
  const value = outputs();
  const parse = structure => parseSystemOutputs(record('system-outputs:v1', value), structure);
  parse('multi-page');
  assert.throws(() => parse('single-page'));
  value.source = 'user';
  parse('single-page');
  value.source = 'default';
  for (const k of Object.keys(value.outputs)) value.outputs[k] = 'omit';
  parse('single-page');
  delete value.outputs.robots;
  assert.throws(() => parse('single-page'));
});
for (const change of [{ home: 'omit' }, { home: 'other' }, { extra: 'compact' }]) {
  test('拒绝页面族选择 ' + JSON.stringify(change), () => assert.throws(() => parsePageFamilies(record('page-families:v1', choices(change)))));
}
test('内容就绪记录覆盖明确结论和待答问题，拒绝缺漏、空回答和重复编号', () => {
  const parse = v => parseContentReadiness(record('content-readiness:v1', v));
  for (const status of ['open', 'answered', 'not-applicable']) {
    const value = readiness();
    value.followUpQuestions[0].status = status;
    parse(value);
  }
  for (const change of [v => v.sourceDescription.text = 'short', v => v.sourceDescription.status = 'unknown',
    v => v.mustChange = [], v => v.mustChange[0].id = 'ask', v => v.mustChange[0].issue = '',
    v => v.followUpQuestions[0].answer = '', v => v.previewAdjustments[0].status = 'removed', v => v.extra = true]) {
    const value = readiness();
    change(value);
    assert.throws(() => parse(value));
  }
});
test('运行时记录限定唯一方法、输出和正式来源', () => {
  assert.equal(parseRuntime(runtime('hugo', null), 'hugo').productionOrigin, null);
  for (const doc of [runtime('hugo'), runtime().repeat(2), runtime().replace('dist', '../dist'),
    runtime().replace('dist', 'public'), runtime().replace('https:', 'http:'), runtime().replace('Version":2', 'Version":1')]) {
    assert.throws(() => parseRuntime(doc, 'plain-static'));
  }
});
test('分析来源、受管接入、转化记录全部有效才能通过实现阶段', t => {
  const { root } = implemented(t, 'https://other.acme.cn');
  configure(root, analytics, true);
  assert.match(audit(root, 'implemented').checks.at(-1).observation, /productionOrigin/);
  write(root, 'docs/site/runtime.md', runtime());
  assert.equal(audit(root, 'implemented').status, 'failed');
  integrate(root, ['index.html'], true);
  assert.equal(audit(root, 'implemented').status, 'failed');
  write(root, 'docs/site/conversion.md', 'analytics fixture');
  assert.equal(audit(root, 'implemented').status, 'passed');
  write(root, 'assets/harness/analytics.js', 'changed');
  assert.equal(audit(root, 'implemented').status, 'failed');
});

test('候选绑定源码、输入、产物与独立检查证据，不能复用其他报告', t => {
  const { root, report } = fixture(t, false);
  const result = audit(root, 'candidate');
  assert.equal(result.status, 'passed', JSON.stringify(result));
  assert.equal(result.candidate, manifest);
  assert.equal(JSON.parse(run(root, 'audit_site', ['--stage', 'candidate', '--candidate', manifest])).status, 'passed');
  assert.equal(audit(root, 'local', manifest).status, 'failed');
  for (const change of [v => v.status = 'not-run', v => v.candidateId = 'other', v => v.schemaVersion = true, v => v.extra = 1,
    v => v.artifact.deploymentId = '', v => v.artifact.path = './dist', v => v.build.exitCode = false, v => v.build.environment = '',
    v => v.source.commit = 'abc', v => v.source.sha256 = '0'.repeat(64), v => v.inputs = {}, v => v.artifact.sha256 = '0'.repeat(64),
    v => v.remainingRisks = [''], v => v.checks.pop(), v => v.checks.find(c => c.id === 'module-components').status = 'not-applicable',
    v => v.checks[0].evidence = [], v => v.checks[0].evidence = v.checks[1].evidence, v => v.checks[0].evidence[0].path = '../other',
    v => v.checks[0].observation = '', v => v.checks[0].evidence[0].sha256 = '0'.repeat(64)]) {
    const value = structuredClone(report);
    change(value);
    write(root, manifest, value);
    assert.equal(audit(root, 'candidate', manifest).status, 'failed', String(change));
  }
  fs.linkSync(path.join(root, 'release/run/content.txt'), path.join(root, 'release/run/link.txt'));
  report.checks[1].evidence = [{ path: 'link.txt', sha256: sha256('content') }];
  write(root, manifest, report);
  assert.match(audit(root, 'candidate').checks.at(-1).observation, /unique/);
});
for (const file of ['robots.txt', '404.html', 'sitemap.xml']) test('不能把系统输出藏到资源目录 ' + file, t => {
  const { root, report } = fixture(t, false);
  fs.renameSync(path.join(root, 'dist', file), write(root, 'dist/assets/' + file, ''));
  bind(root, report);
  assert.match(audit(root, 'candidate').checks.at(-1).observation, /system output/);
});
test('候选拒绝空正式来源、未处理问题和产物占位文案', t => {
  const { root, report } = fixture(t, false, null);
  assert.match(audit(root, 'candidate').checks.at(-1).observation, /productionOrigin/);
  write(root, 'docs/site/runtime.md', runtime());
  const ready = readiness();
  ready.mustChange[0].status = 'open';
  write(root, 'docs/site/content.md', record('content-readiness:v1', ready));
  bind(root, report);
  assert.match(audit(root, 'candidate').checks.at(-1).observation, /open/);
  write(root, 'docs/site/content.md', record('content-readiness:v1', readiness()));
  write(root, 'dist/data.json', { copy: '本地设计预览' });
  bind(root, report);
  assert.match(audit(root, 'candidate').checks.at(-1).observation, /data.json/);
});

// 最后一项证据读完再改变输入，确认尾复读发现验证期间的变化。
for (const file of ['index.html', 'docs/site/structure.md', 'dist/index.html', 'release/run/content.txt', manifest]) {
  test('审计期间改变 ' + file, t => {
    const { root } = fixture(t, false);
    const original = fs.readFileSync;
    t.mock.method(fs, 'readFileSync', (target, ...args) => {
      const bytes = original(target, ...args);
      if (target === path.join(root, 'release/run/delivery.txt')) fs.appendFileSync(path.join(root, file), ' ');
      return bytes;
    });
    assert.match(audit(root, 'candidate').checks.at(-1).observation, /changed during/);
  });
}
