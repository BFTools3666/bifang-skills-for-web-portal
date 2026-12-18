import test from 'node:test';
import assert from 'node:assert/strict';
import { snapshot, approved } from '../scripts/content_exceptions.mjs';
import { audit } from '../scripts/audit_site.mjs';
import { contentGate } from '../scripts/site_quality.mjs';
import { fixture, manifest, bind, readiness, record } from './block_review_fixture.mjs';
import { read, run, write } from './helpers.mjs';

const file = 'docs/site/content.md';
function setup(t, local = true) {
  const state = fixture(t, local);
  const { root } = state;
  const entry = { id: 'sample', kind: 'contact', status: 'simulated', readinessIds: ['ask'], sourcePaths: [file],
    artifactPaths: ['index.html'], values: ['help@acme.invalid'], replacement: 'replace before publication' };
  const ready = readiness();
  ready.followUpQuestions[0].status = 'open';
  const registry = { schemaVersion: 1, items: [entry] };
  const doc = record('content-readiness:v1', ready) + record('demo-content:v1', registry);
  write(root, file, doc);
  const exception = { id: 'permit', demoId: entry.id, status: 'active', uses: ['content-acceptance'], userInstruction: 'keep sample',
    instructionSource: 'fixture', confirmedOn: '2026-01-02', snapshot: snapshot(root, entry) };
  const withException = (value = exception) => doc + record('content-exceptions:v1', { schemaVersion: 1, items: [value] });
  return { ...state, entry, ready, registry, doc, exception, withException };
}

test('快照只读且不自行授权，授权记录不参与自身摘要', t => {
  const { root, report, entry, doc, exception, withException } = setup(t);
  const result = JSON.parse(run(root, 'content_exceptions', ['--snapshot', entry.id]));
  assert.deepEqual(result, exception.snapshot);
  assert.equal(read(root, file), doc);
  bind(root, report);
  assert.equal(audit(root, 'local', manifest).status, 'failed');
  report.contentMode = 'demo';
  bind(root, report);
  assert.match(audit(root, 'local', manifest).checks.at(-1).observation, /Demo content remains/);
  write(root, file, withException());
  assert.deepEqual(snapshot(root, entry), result);
  report.contentMode = 'formal';
  bind(root, report);
  assert.match(audit(root, 'local', manifest).checks.at(-1).observation, /explicit acceptance exception/);
});

test('内容验收和发布授权范围分别核对，任一缺失、撤回或资料变化时失效', t => {
  const { root, report, entry, registry, exception, withException } = setup(t, false);
  for (const uses of [['publication'], ['content-acceptance'], ['content-acceptance', 'publication']]) {
    write(root, file, withException({ ...exception, uses }));
    bind(root, report);
    assert.equal(audit(root, 'candidate', manifest).status, uses.length === 2 ? 'passed' : 'failed');
  }
  const approve = value => approved(root, withException(value), registry, 'content-acceptance');
  assert.equal(approve({ ...exception, status: 'revoked' }).size, 0);
  for (const change of [{ uses: [] }, { uses: ['other'] }, { demoId: 'unknown' }, { instructionSource: '' },
    { confirmedOn: '2026-02-30' }, { status: 'pending' }]) assert.throws(() => approve({ ...exception, ...change }));
  entry.replacement = 'changed';
  assert.throws(() => approve(exception), /stale/);
  entry.replacement = 'replace before publication';
  write(root, file, withException() + 'change');
  assert.throws(() => approve(exception), /stale/);
});

test('演示模式仍拒绝未登记问题、越界路径、真实邮箱和开放视觉缺陷', t => {
  const { root, ready, doc, entry, report } = setup(t);
  const check = e => contentGate(root, record('demo-content:v1', { schemaVersion: 1, items: [e] }), ready, 'demo');
  for (const change of [{ sourcePaths: ['../outside'] }, { sourcePaths: ['*'] }, { artifactPaths: ['/root'] },
    { readinessIds: ['view'] }, { values: ['real@company.cn'] }, { sourcePaths: ['missing'] }]) {
    assert.throws(() => check({ ...entry, ...change }));
  }
  ready.previewAdjustments[0].status = 'open';
  assert.throws(() => contentGate(root, doc, ready, 'demo'), /open/);
  write(root, 'dist/index.html', read(root, 'dist/index.html') + '<a href="mailto:help@acme.invalid">Contact</a>');
  report.contentMode = 'demo';
  bind(root, report);
  assert.match(audit(root, 'local', manifest).checks.at(-1).observation, /actionable/);
});
