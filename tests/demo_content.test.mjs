import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT } from '../scripts/io.mjs';
import { prepare } from '../scripts/prepare_demo_content.mjs';
import { json, read, run, site, write } from './helpers.mjs';

const multi = { multilingual: true, languages: ['zh-CN', 'en'], translationWorkflow: 'manual', urlStrategy: 'prefix-all' };
const collections = ['articles', 'help-center', 'changelog'];
const dest = '.harness/demo-content';

test('中英素材、数量、共享图片和版本分页保持一致', t => {
  const root = site(t, multi);
  const preview = prepare(root, ['help-center']);
  assert.deepEqual(preview.files, ['help-center.en.json', 'help-center.zh-CN.json']);
  assert.equal(fs.existsSync(preview.output), false);
  const result = JSON.parse(run(root, 'prepare_demo_content', ['--collections', ...collections, '--languages', ...multi.languages, '--apply']));
  assert.equal(result.files.length, 7);
  assert.deepEqual(prepare(root, collections, undefined, true).reused, result.files);
  for (const [i, name] of collections.entries()) {
    const [zh, en] = multi.languages.map(lang => json(result.output, name + '.' + lang + '.json'));
    assert.equal(zh.items.length, [13, 6, 3][i]);
    assert.deepEqual(zh.items.map(i => i.id), en.items.map(i => i.id));
    if (name === 'articles') {
      assert.equal(zh.pageSize, 12);
      assert.ok(zh.items.every(i => i.cover === 'shared-cover.svg' && i.body && i.summary && i.author && i.publishedAt));
    }
    if (name === 'changelog') assert.deepEqual(en.presentationByMode, { compact: { pagination: false, pageSize: null }, complete: { pagination: true, pageSize: 2 } });
  }
  assert.doesNotMatch(read(result.output, 'shared-cover.svg'), /<image/);
});

test('冲突或源文件缺失时整批零写入', t => {
  const root = site(t, multi);
  write(root, dest + '/changelog.en.json', 'user');
  assert.throws(() => prepare(root, collections, undefined, true), /differs/);
  assert.equal(read(root, dest + '/changelog.en.json'), 'user');
  fs.unlinkSync(path.join(root, 'assets/demo/content.en.json'));
  assert.throws(() => prepare(root, collections, undefined, true));
  assert.deepEqual(fs.readdirSync(path.join(root, dest)), ['changelog.en.json']);
});

test('只允许已配置且有真实译文的集合', t => {
  assert.throws(() => prepare(ROOT, collections), /project/);
  assert.throws(() => prepare(site(t, null), collections), /configure/);
  const root = site(t, { ...multi, languages: ['en', 'en-GB', 'fr', 'zh-Hant'] });
  assert.deepEqual(prepare(root, ['help-center'], ['en-GB']).files, ['help-center.en-GB.json']);
  for (const languages of [['zh-Hant'], ['fr'], ['../en'], [], ['en', 'en']]) assert.throws(() => prepare(root, collections, languages, true));
  for (const names of [[], ['other'], ['articles', 'articles']]) assert.throws(() => prepare(root, names, ['en'], true));
  assert.ok(!fs.existsSync(path.join(root, dest)));
});
