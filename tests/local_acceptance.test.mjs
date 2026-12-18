import assert from 'node:assert/strict';
import test from 'node:test';
import path from 'node:path';
import fs from 'node:fs';
import { audit } from '../scripts/audit_site.mjs';
import { previewOrigin } from '../scripts/local_acceptance.mjs';
import { configure } from '../scripts/configure_analytics.mjs';
import { integrate } from '../scripts/integrate_analytics.mjs';
import { bind, fixture, manifest } from './block_review_fixture.mjs';
import { analytics, run, write } from './helpers.mjs';

const local = root => audit(root, 'local', manifest);
test('本地报告独立于正式来源和候选，不授予发布资格', t => {
  const { root, report } = fixture(t, true, null);
  const result = local(root);
  assert.equal(result.status, 'passed', JSON.stringify(result));
  assert.equal(result.releaseEligible, false);
  assert.equal(audit(root, 'candidate', manifest).status, 'failed');
  assert.equal(audit(root, 'local').status, 'failed');
  assert.deepEqual(JSON.parse(run(root, 'audit_site', ['--stage', 'local', '--candidate', manifest])), result);
  configure(root, analytics, true);
  integrate(root, ['index.html'], true);
  write(root, 'docs/site/conversion.md', 'consent fixture');
  bind(root, report);
  assert.equal(local(root).status, 'passed');
});

for (const value of ['http://localhost', 'http://127.0.0.1:8080', 'https://[::1]:443']) {
  test('回环预览地址 ' + value, () => assert.equal(previewOrigin(value), value));
}
for (const value of ['https://domain.cn', 'http://127.0.0.1/', 'http://127.0.0.1:0', 'http://localhost:088',
  'http://localhost?key=a', 'http://other@localhost', 'file:///test', 'http://[::2]', 'http://localhost:65536']) {
  test('拒绝预览地址 ' + value, () => assert.throws(() => previewOrigin(value)));
}
test('检查、页面、区块、延后项和证据不可伪造或缺省', t => {
  const { root, report } = fixture(t);
  assert.equal(audit(root, 'candidate', manifest).status, 'failed');
  for (const change of [v => v.schemaVersion = 2, v => v.contentMode = 'other', v => v.reportId = 'another',
    v => v.checks.pop(), v => v.checks[1].status = 'not-run', v => v.checks[0].evidence = [],
    v => v.checks[0].evidence = v.checks[1].evidence, v => v.checks[0].evidence[0].sha256 = '0'.repeat(64),
    v => v.deferred.pop(), v => v.deferred[0].reason = '', v => v.deferred[0].id = 'content', v => v.build.exitCode = 1,
    v => v.pages.pop(), v => v.pages[0].language = 'de', v => v.pages[0].familyId = 'news', v => v.pages[0].path = '../index.html',
    v => v.pages[0].anchor = 'missing', v => v.pages.push(v.pages[0]), v => v.blockCoverage.pop(),
    v => v.blockCoverage[1].anchor = v.blockCoverage[0].anchor, v => v.blockCoverage[0].anchor = null,
    v => v.artifact.sha256 = '0'.repeat(64), v => v.source.sha256 = '0'.repeat(64)]) {
    const value = structuredClone(report);
    change(value);
    write(root, manifest, value);
    assert.equal(local(root).status, 'failed', String(change));
  }
});
test('多语言报告必须覆盖每种语言及专项检查', t => {
  const { root, report } = fixture(t, true, null, { multilingual: true, languages: ['en', 'zh-CN'],
    urlStrategy: 'prefix-all', translationWorkflow: 'manual' });
  assert.equal(local(root).status, 'passed');
  const page = report.pages.pop();
  write(root, manifest, report);
  assert.match(local(root).checks.at(-1).observation, /coverage/);
  report.pages.push(page);
  report.checks.pop();
  write(root, manifest, report);
  assert.match(local(root).checks.at(-1).observation, /multilingual/);
});
test('仅允许记录的预览地址，拒绝占位联系方式和产物变化', t => {
  const { root, report } = fixture(t);
  for (const value of [report.previewOrigin, 'http://localhost:8080', 'info@example.net', '本地设计预览']) {
    write(root, 'dist/copy.json', { value });
    bind(root, report);
    assert.equal(local(root).status, value === report.previewOrigin ? 'passed' : 'failed');
  }
  fs.unlinkSync(path.join(root, 'dist/copy.json'));
  assert.match(local(root).checks.at(-1).observation, /sha256/);
});
