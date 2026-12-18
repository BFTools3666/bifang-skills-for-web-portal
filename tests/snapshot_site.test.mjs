import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createSnapshot, recordDeployment, verifySnapshot } from '../scripts/snapshot_site.mjs';
import { sha256Source, sha256Artifact } from '../scripts/audit_records.mjs';
import { runtime } from './block_review_fixture.mjs';
import { json, read, run, scratch, site, symlink, write } from './helpers.mjs';

const create = root => createSnapshot(root, 'base', 'release/proof');
function example(t) {
  const root = site(t);
  write(root, 'docs/site/runtime.md', runtime());
  write(root, 'dist/index.html', 'ready');
  write(root, 'release/proof/log.txt', 'proof');
  return root;
}
test('源码、输出、证据摘要与审计一致，移动后仍可复验', t => {
  const root = example(t);
  const ignored = ['.git/config', 'release/archive/data', 'node_modules/pkg/index.js', 'test-results/log', 'playwright-report/report'];
  const included = ['.hidden', '.gitignore', 'nested/node_modules/lib/file', 'docs/site/status.md'];
  for (const name of [...ignored, ...included]) write(root, name, name);
  write(path.dirname(root), '.git/config', 'parent');
  const before = sha256Source(root, 'dist');
  const { snapshot, manifestSha256 } = create(root);
  const manifest = json(snapshot, 'manifest.json');
  assert.equal(manifest.source.sha256, before);
  for (const name of ignored) assert.ok(!Object.hasOwn(manifest.source.files, name));
  for (const name of included) assert.ok(Object.hasOwn(manifest.source.files, name));
  assert.equal(manifest.artifact.sha256, sha256Artifact(path.join(root, 'dist')));
  write(root, 'dist/index.html', 'changed');
  write(root, 'release/proof/log.txt', 'changed');
  assert.throws(() => create(root), /already exists/);
  const moved = path.join(scratch(t), 'base');
  fs.renameSync(snapshot, moved);
  assert.equal(verifySnapshot(moved).manifestSha256, manifestSha256);
  assert.equal(read(moved, 'artifact/index.html'), 'ready');
  assert.equal(read(moved, 'evidence/log.txt'), 'proof');
});
test('拒绝覆盖空目录与目录越界，限制标识和证据来源', t => {
  const root = example(t);
  for (const id of ['../outside', 'A', 'aux', 'con', 'com1', 'nul', 'a'.repeat(65)]) {
    assert.throws(() => createSnapshot(root, id, 'release/proof'), /ID/);
  }
  for (const value of ['release/snapshots', 'release/snapshot-deployments', 'release/../test', 'release/proof/log.txt', '/abs']) {
    assert.throws(() => createSnapshot(root, 'base', value));
  }
  const target = path.join(root, 'release/snapshots/base');
  fs.mkdirSync(target, { recursive: true });
  assert.throws(() => create(root), /already exists/);
  assert.deepEqual(fs.readdirSync(target), []);
  write(path.dirname(root), 'harness.json', '{}');
  assert.throws(() => create(root), /nested/);
});
test('快照不收集凭据、私钥或含真实密钥的示例配置', t => {
  const root = example(t);
  for (const name of ['.env', '.env.local', 'dist/id_rsa', 'cert.key', 'release/proof/key.pem', '.env.example', 'credentials.json']) {
    const file = write(root, name, 'API_KEY=nonplaceholder');
    assert.throws(() => create(root), /potential secret/);
    fs.unlinkSync(file);
  }
  assert.ok(!fs.existsSync(path.join(root, 'release/snapshots')));
  write(root, '.env.example', 'API_KEY=replace_me');
  assert.equal(create(root).status, 'snapshot-created');
});
test('拒绝原始链接、快照内容变化、缺文件、重复字段及额外条目', t => {
  const root = example(t);
  const link = path.join(root, 'dist/link');
  if (!symlink(t, path.join(root, 'harness.json'), link)) return;
  assert.throws(() => create(root), /linked/);
  fs.unlinkSync(link);
  const { snapshot } = create(root);
  for (const file of ['artifact/index.html', 'source/README.md', 'evidence/log.txt', 'extra', 'source/extra']) {
    const target = path.join(snapshot, file);
    const before = fs.existsSync(target) ? fs.readFileSync(target) : null;
    write(snapshot, file, 'bad');
    assert.throws(() => verifySnapshot(snapshot));
    fs.unlinkSync(target);
    if (before) {
      assert.throws(() => verifySnapshot(snapshot));
      fs.writeFileSync(target, before);
    }
  }
  const raw = read(snapshot, 'manifest.json');
  for (const invalid of [raw.replace('{', '{"schemaVersion":1,'), raw.replace('{', '{"extra":true,'), raw.replace('release/proof', '../other')]) {
    write(snapshot, 'manifest.json', invalid);
    assert.throws(() => verifySnapshot(snapshot));
  }
});
test('部署关联分开记录，须与快照来源匹配且不可覆盖', t => {
  const root = example(t);
  const { snapshot, manifestSha256 } = create(root);
  const record = origin => recordDeployment(root, 'base', 'delivery', 'id-1', origin);
  assert.throws(() => record('https://other.acme.cn'), /origin/);
  const result = record('https://www.acme.cn');
  assert.equal(result.deploymentVerification, 'not-performed-by-this-tool');
  assert.equal(json(root, 'release/snapshot-deployments/delivery.json').snapshotManifestSha256, manifestSha256);
  assert.throws(() => record('https://www.acme.cn'));
  assert.equal(verifySnapshot(snapshot).manifestSha256, manifestSha256);
});
for (const name of ['README.md', 'dist/index.html', 'release/proof/log.txt']) test('复制期间源文件发生变化 ' + name, t => {
  const root = example(t);
  const original = fs.writeFileSync;
  t.mock.method(fs, 'writeFileSync', (file, ...args) => {
    original(file, ...args);
    if (path.basename(file) === 'manifest.json') original(path.join(root, name), 'changed');
  });
  assert.throws(() => create(root), /changed during/);
  assert.ok(!fs.existsSync(path.join(root, 'release/snapshots/base')));
});
test('命令行创建及离线复验', t => {
  const root = example(t);
  const args = ['create', '--snapshot-id', 'base', '--evidence', 'release/proof'];
  const result = JSON.parse(run(root, 'snapshot_site', args));
  assert.equal(JSON.parse(run(root, 'snapshot_site', ['verify', '--snapshot', result.snapshot])).manifestSha256, result.manifestSha256);
  assert.equal(JSON.parse(run(root, 'snapshot_site', args, 1)).status, 'failed');
});
