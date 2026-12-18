import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT } from '../scripts/io.mjs';
import { prepare } from '../scripts/prepare_site_build.mjs';
import { runtime } from './block_review_fixture.mjs';
import { read, run, scratch, site, symlink, write } from './helpers.mjs';

for (const [method, dir] of [['hugo', 'public'], ['plain-static', 'dist']]) test('构建准备预览、旧页面备份和重复编号 ' + method, t => {
  const root = site(t, { method });
  write(root, 'docs/site/runtime.md', runtime(method));
  const first = JSON.parse(run(root, 'prepare_site_build', ['--build-id', 'first', '--apply']));
  assert.equal(first.backupPath, null);
  assert.equal(first.buildExecuted, false);
  const empty = prepare(root, 'second', true);
  assert.deepEqual(empty.previousArtifact, { exists: true, files: 0, sha256: null });
  assert.ok(fs.statSync(empty.backupPath).isDirectory());
  write(root, dir + '/retired/page.html', 'old');
  const preview = prepare(root, 'third');
  assert.ok(!fs.existsSync(preview.backupPath));
  const result = prepare(root, 'third', true);
  assert.deepEqual(result.previousArtifact, preview.previousArtifact);
  assert.equal(read(result.backupPath, 'retired/page.html'), 'old');
  assert.deepEqual(fs.readdirSync(result.artifactPath), []);
  assert.throws(() => prepare(root, 'third', true), /already exists/);
});
test('拒绝源码仓、非法编号、错误运行时、非目录和链接', t => {
  assert.throws(() => prepare(ROOT, 'build'), /downstream/);
  const root = site(t);
  assert.throws(() => prepare(root, '../escape'), /build-id/);
  write(root, 'docs/site/runtime.md', runtime('hugo'));
  assert.throws(() => prepare(root, 'build'), /method/);
  write(root, 'docs/site/runtime.md', runtime());
  const file = write(root, 'dist', 'keep');
  assert.throws(() => prepare(root, 'build'), /directory/);
  fs.unlinkSync(file);
  if (symlink(t, scratch(t), file, 'dir')) assert.throws(() => prepare(root, 'build'), /linked/);
});
test('输出发生并发改动时保留原目录', t => {
  const root = site(t);
  write(root, 'docs/site/runtime.md', runtime());
  const file = write(root, 'dist/index.html', 'old');
  const original = fs.readFileSync;
  t.mock.method(fs, 'readFileSync', (name, ...args) => {
    const result = original(name, ...args);
    if (name === file) fs.writeFileSync(file, 'changed');
    return result;
  });
  assert.throws(() => prepare(root, 'build', true), /changed/);
  assert.ok(fs.existsSync(path.join(root, 'dist/index.html')));
});
