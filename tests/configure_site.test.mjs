import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT, writeChecked } from '../scripts/io.mjs';
import { configure } from '../scripts/configure_site.mjs';
import { inventory } from '../scripts/audit_records.mjs';
import { json, profile, read, run, scratch, site, write } from './helpers.mjs';

const file = '.harness/site-profile.json';

test('配置预览与应用仅影响站点配置，重复应用零改动', t => {
  const root = site(t, null), before = inventory(root);
  const preview = configure(root, profile);
  assert.ok(preview.contentTemplate.endsWith('marketing-standard.md'));
  assert.deepEqual(inventory(root), before);
  const applied = configure(root, profile, true);
  assert.deepEqual(applied.siteProfile, json(root, file));
  assert.deepEqual(applied.changes, preview.changes);
  assert.deepEqual(configure(root, profile, true).changes, {});
  const after = inventory(root);
  assert.deepEqual(Object.keys(after).filter(k => before[k] !== after[k]), [file]);
});

test('保留未重新指定的类型，显式完整输入修复语义错误', t => {
  const root = site(t, { siteType: 'blog' });
  assert.equal(configure(root, profile).siteProfile.siteType, 'blog');
  write(root, file, { siteType: 'old', status: 'invalid' });
  const input = write(scratch(t), 'profile.json', '\ufeff' + JSON.stringify({ ...profile, siteType: 'product' }));
  assert.equal(JSON.parse(run(root, 'configure_site', ['--profile', input, '--apply'])).siteProfile.siteType, 'product');
});

test('非法选择或上游工程禁止改写', t => {
  const root = site(t, null), before = read(root, file);
  for (const value of [{}, { ...profile, templateId: 'blog-standard' }, json(root, file)]) {
    assert.throws(() => configure(root, value, true));
    assert.equal(read(root, file), before);
  }
  assert.throws(() => configure(ROOT, profile, true), /downstream/);
});

test('写入前比对旧字节，拒绝并发创建或替换，清理临时文件', t => {
  const dir = scratch(t), target = write(dir, 'config', 'new');
  for (const before of [null, Buffer.from('old')]) assert.throws(() => writeChecked(target, 'bad', before), /refusing/);
  assert.equal(fs.readFileSync(target, 'utf8'), 'new');
  assert.deepEqual(fs.readdirSync(path.dirname(target)), ['config']);
});
