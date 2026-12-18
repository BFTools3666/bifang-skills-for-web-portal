import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, sha256 } from '../scripts/io.mjs';
import { initialize, questionnaire } from '../scripts/initialize_site.mjs';
import { validate } from '../scripts/validate_harness.mjs';
import { COMMON_FILES, SOURCE_ONLY_FILES } from '../scripts/harness_files.mjs';
import { args, json, profile, read, run, scratch, site, write } from './helpers.mjs';

test('无参数输出唯一标准问卷，不写入站点', t => {
  assert.equal(run(ROOT, 'initialize_site'), questionnaire());
  assert.equal(run(ROOT, 'initialize_site', ['--questionnaire']), questionnaire());
  assert.match(run(ROOT, 'initialize_site', ['--questionnaire', '--apply'], 1), /cannot be combined/);
  const root = scratch(t);
  for (const doc of ['', read(ROOT, 'templates/initialization-form.md').repeat(2)]) {
    write(root, 'templates/initialization-form.md', doc);
    assert.throws(() => questionnaire(root), /questionnaire/);
  }
});

test('命令行可预览、创建和移动独立站点，未带入初始化器或未登记资料', t => {
  const parent = scratch(t), target = path.join(parent, 'portal');
  const argv = ['--target', target, '--slug', 'example'];
  assert.match(run(ROOT, 'initialize_site', [...argv, '--apply'], 1), /--name/);
  argv.push('--name', '示例 <test> [page] $&');
  const preview = JSON.parse(run(ROOT, 'initialize_site', argv));
  assert.equal(preview.status, 'preview');
  assert.equal(preview.siteProfile.status, 'draft');
  assert.equal(fs.existsSync(target), false);
  const result = JSON.parse(run(ROOT, 'initialize_site', [...argv, '--apply']));
  assert.deepEqual(result.files, preview.files);
  for (const file of [...SOURCE_ONLY_FILES, '.gitignore', 'scripts/workspace.mjs', 'docs/site', 'index.html']) {
    assert.ok(!fs.existsSync(path.join(target, file)), file);
  }
  assert.equal(result.files.filter(file => file.startsWith('templates/content-structures/')).length, 5);
  assert.ok(read(target, 'README.md').includes('示例 \\<test\\> \\[page\\] $&'));
  const moved = path.join(parent, 'new');
  fs.renameSync(target, moved);
  assert.match(run(moved, 'validate_harness'), /validated/);
  assert.throws(() => initialize({ ...args(target), source: moved }), /terminal/);
});

for (const bifangMember of [true, false]) test('核对每个来源路径与安装摘要，成员模式 ' + bifangMember, t => {
  const root = path.join(scratch(t), 'site');
  initialize({ ...args(root), apply: true, bifangMember });
  const routing = bifangMember ? 'WEBSITE.md' : 'AGENTS.md';
  assert.ok(!fs.existsSync(path.join(root, bifangMember ? 'AGENTS.md' : 'WEBSITE.md')));
  const { files } = json(root, '.harness/upstream-lock.json');
  assert.deepEqual(Object.keys(files).sort(), [...COMMON_FILES, routing, 'README.md'].sort());
  for (const [name, entry] of Object.entries(files)) {
    assert.equal(sha256(fs.readFileSync(path.join(ROOT, entry.sourcePath))), entry.sourceSha256);
    assert.equal(sha256(fs.readFileSync(path.join(root, name))), entry.installedSha256);
  }
  assert.deepEqual(validate(root), []);
});

for (const change of [{ slug: 'A_' }, { slug: 'a--b' }, { slug: 'a'.repeat(65) }, { name: ' ' }, { name: 'a\nb' },
  { name: 'a'.repeat(121) }, { profile: { schemaVersion: 2, status: 'draft' } }, { profile }, { profile: [] }]) {
  test('初始化不写入非法身份或配置 ' + JSON.stringify(change), t => {
    const target = path.join(scratch(t), 'site');
    assert.throws(() => initialize({ ...args(target), ...change, apply: true }));
    assert.ok(!fs.existsSync(target));
  });
}
test('拒绝嵌套、相对路径或缺失上级目录', t => {
  for (const dir of ['relative', ROOT, path.dirname(ROOT), path.join(ROOT, 'child'), path.join(scratch(t), 'absent/child')]) {
    assert.throws(() => initialize(args(dir)));
  }
  assert.throws(() => initialize(args(path.join(site(t), 'nested'))), /another Harness/);
});
test('错误源码和断链在创建前被拦截', t => {
  const source = scratch(t), target = path.join(scratch(t), 'site');
  write(source, 'harness.json', json(ROOT, 'harness.json'));
  assert.throws(() => initialize({ ...args(target), source, apply: true }), /invalid source/);
  assert.ok(!fs.existsSync(target));
  const root = site(t);
  write(root, 'README.md', '[missing](absent.md)\n[escape](../site2)');
  assert.equal(validate(root).filter(line => line.includes('broken')).length, 2);
});
test('来源锁、角色、归一化配置及专用文件边界', t => {
  const root = site(t);
  for (const [name, changes] of [
    ['harness.json', [{ kind: [] }, { schemaVersion: true }, { initialized: false }, { name: ' ' }]],
    ['.harness/upstream-lock.json', [{ files: {} }, { schemaVersion: true }, { sourceVersion: 'v1' }]],
    ['.harness/site-profile.json', [{ schemaVersion: true }, { method: 'unknown' }, { languages: [] }]],
  ]) {
    const before = json(root, name);
    for (const change of changes) {
      write(root, name, { ...before, ...change });
      assert.ok(validate(root).length, name);
    }
    write(root, name, before);
  }
  const file = '.harness/upstream-lock.json', lock = json(root, file);
  lock.files['README.md'].sourcePath = '../README.md';
  write(root, file, lock);
  assert.match(validate(root).join(' '), /sourcePath/);
  write(root, 'scripts/initialize_site.mjs', '');
  assert.match(validate(root).join(' '), /source-only/);
});
