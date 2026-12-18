import test from 'node:test';
import assert from 'node:assert/strict';
import { ROOT, parseJson } from '../scripts/io.mjs';
import { initialProfile, normalizeLanguage, normalizeProfile, SITE_TEMPLATES } from '../scripts/site_profile.mjs';
import { json, profile } from './helpers.mjs';

test('首次草稿只默认营销型，保存已知选项后仍可配置', () => {
  const draft = initialProfile();
  assert.deepEqual(draft, { schemaVersion: 3, status: 'draft', siteType: 'marketing', templateId: null,
    pageStructure: null, method: null, defaultLanguage: null, multilingual: null, languages: [], urlStrategy: null, translationWorkflow: null });
  assert.equal(normalizeProfile({ ...draft, method: 'hugo' }).status, 'draft');
  assert.deepEqual(normalizeProfile({ ...draft, ...profile }).languages, ['en']);
});

for (const [siteType, [, templateId, pageStructure]] of Object.entries(SITE_TEMPLATES)) {
  for (const method of ['hugo', 'plain-static']) test(siteType + ' / ' + method, () => {
    const config = normalizeProfile({ ...profile, siteType, method });
    assert.deepEqual(config, { ...profile, siteType, method, templateId, pageStructure,
      languages: ['en'], urlStrategy: 'single', translationWorkflow: 'not-applicable' });
  });
}
for (const key of ['single', 'multilingual']) test('完整配置 ' + key, () => {
  const example = json(ROOT, 'templates/site-profile.' + key + '.json');
  assert.deepEqual(normalizeProfile(example), example);
});
const multi = { ...profile, multilingual: true, languages: ['en', 'zh-hant-tw'],
  urlStrategy: 'prefix-secondary', translationWorkflow: 'ai-assisted-reviewed' };
test('语言标签统一大小写并保留明确的多语策略', () => {
  assert.deepEqual(normalizeProfile(multi).languages, ['en', 'zh-Hant-TW']);
  assert.equal(normalizeLanguage('es-419'), 'es-419');
});
for (const invalid of [{ method: 'astro' }, { method: 'next' }, { method: null }, { siteType: 'docs' }, { siteType: null },
  { status: 'active' }, { defaultLanguage: null }, { defaultLanguage: 3 }, { defaultLanguage: 'en_US' },
  { languages: ['en', 'EN'] }, { languages: ['fr'] }, { languages: ['en', 'fr'] }, { multilingual: 1 }, { multilingual: null },
  { schemaVersion: true }, { schemaVersion: 2 }, { unknown: 1 }, { templateId: 'blog-standard' }, { pageStructure: 'auto' },
  { siteType: 'landing', pageStructure: 'multi-page' }, { multilingual: true }, { ...multi, languages: ['en'] },
  { ...multi, urlStrategy: 'single' }, { ...multi, translationWorkflow: null }, { ...multi, languages: 'en' },
  { status: 'draft', templateId: 'marketing-standard' }]) {
  test('拒绝无效配置 ' + JSON.stringify(invalid), () => assert.throws(() => normalizeProfile({ ...profile, ...invalid })));
}
test('拒绝浮点版本号和转义后的重名字段', () => {
  assert.throws(() => parseJson('{"schemaVersion":3.0}'), /integer/);
  assert.throws(() => parseJson('{"data":[{"x":2,"\\u0078":1}]}'), /duplicate JSON field/);
  assert.deepEqual(parseJson('[{"x":1},{"x":2}]'), [{ x: 1 }, { x: 2 }]);
});
