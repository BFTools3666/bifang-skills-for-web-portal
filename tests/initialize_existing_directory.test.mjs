import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT } from '../scripts/io.mjs';
import { initialize } from '../scripts/initialize_site.mjs';
import { args, read, run, scratch, symlink, write } from './helpers.mjs';

test('空目录沿用，外层仓库与站点内已有资料都保留', t => {
  const parent = scratch(t), target = path.join(parent, 'site');
  write(parent, '.git/config', 'local');
  fs.mkdirSync(target);
  const ino = fs.statSync(target).ino;
  assert.equal(initialize(args(target)).targetState, 'empty');
  for (const file of ['.git/config', '.gitignore', 'docs/private.md', 'assets/image.svg']) write(target, file, file);
  const plan = initialize(args(target));
  assert.deepEqual(plan.existingEntries, ['.git', '.gitignore', 'assets', 'docs']);
  assert.equal(plan.requiresConfirmation, true);
  const argv = ['--target', target, '--name', '目录', '--slug', 'site', '--apply'];
  assert.match(run(ROOT, 'initialize_site', argv, 1), /allow-nonempty/);
  assert.equal(JSON.parse(run(ROOT, 'initialize_site', [...argv, '--allow-nonempty'])).status, 'created');
  assert.equal(fs.statSync(target).ino, ino);
  for (const file of ['.git/config', '.gitignore', 'docs/private.md', 'assets/image.svg']) assert.equal(read(target, file), file);
});

for (const name of ['README.md', 'scripts', 'scripts/initialize_site.mjs', '.harness/site-profile.json', 'docs/SEO.md']) {
  test('确认复用后仍拒绝覆盖 ' + name, t => {
    const target = scratch(t), options = { ...args(target), allowNonempty: true };
    assert.ok(initialize(options).canApply);
    write(target, name, 'before');
    assert.ok(initialize(options).conflicts.includes(name));
    assert.throws(() => initialize({ ...options, apply: true }), /conflicting/);
    assert.equal(read(target, name), 'before');
    assert.equal(fs.readdirSync(target).length, 1);
  });
}
test('预览后目录改变需要确认，普通文件不能成为目标', t => {
  const root = scratch(t), target = path.join(root, 'site');
  assert.equal(initialize(args(target)).targetState, 'new');
  write(root, 'site', 'keep');
  assert.throws(() => initialize(args(target)), /directory/);
  assert.equal(read(root, 'site'), 'keep');
  write(root, '.existing', 'keep');
  assert.throws(() => initialize({ ...args(root), apply: true }), /nonempty/);
});
test('父级链接和计划内目录链接都不能重定向写入', t => {
  const target = scratch(t), outside = scratch(t);
  const link = path.join(target, 'scripts');
  if (!symlink(t, outside, link, 'dir')) return;
  for (const dir of [target, path.join(link, 'site')]) {
    assert.throws(() => initialize({ ...args(dir), apply: true, allowNonempty: true }), /linked/);
  }
  assert.deepEqual(fs.readdirSync(outside), []);
});
