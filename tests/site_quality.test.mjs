import test from 'node:test';
import assert from 'node:assert/strict';
import { ROOT } from '../scripts/io.mjs';
import { blueprint, catalog, pagePlan, visualIntent } from '../scripts/site_quality.mjs';
import { families } from '../scripts/audit_records.mjs';
import { choices, planFor, record, visual } from './block_review_fixture.mjs';
import { run, scratch, write } from './helpers.mjs';

const data = catalog(ROOT);
for (const siteType of Object.keys(data.types)) test('各栏目蓝图和质量契约 ' + siteType, () => {
  for (const family of families) {
    const spec = blueprint(data, siteType, family);
    assert.ok(spec.focus && spec.blocks.length);
    for (const block of spec.blocks) {
      assert.ok(block.minimum.length && block.layoutRule && block.layoutRule !== '$layout');
      assert.ok(block.minimum.every(item => item.requirement && item.requirement !== '$display'));
    }
  }
  const selected = choices({ news: 'complete', changelog: 'complete' });
  const plan = planFor(ROOT, selected, siteType);
  assert.deepEqual(pagePlan(ROOT, record('page-blocks:v1', plan), { siteType }, selected), plan);
});

test('下载栏目重点随站点类型变化，CLI 使用同一份契约', () => {
  const install = type => blueprint(data, type, 'downloads').blocks.find(b => b.id === 'installation');
  assert.notEqual(install('product').question, install('corporate').question);
  assert.match(install('blog').display, /阅读/);
  assert.match(install('product').display, /安装/);
  assert.deepEqual(JSON.parse(run(ROOT, 'site_quality', ['--type', 'marketing', '--family', 'home'])), blueprint(data, 'marketing', 'home'));
});
test('必备区块允许换序，条件区块必须明确决定并提供内容', () => {
  const selected = choices({ articles: 'compact' });
  const plan = planFor(ROOT, selected);
  const verify = p => pagePlan(ROOT, record('page-blocks:v1', p), { siteType: 'marketing' }, selected);
  plan.families.home.blocks.reverse();
  verify(plan);
  for (const id of ['process', 'value', 'resources']) {
    const value = structuredClone(plan);
    value.families.home.blocks = value.families.home.blocks.filter(b => b.id !== id);
    assert.throws(() => verify(value), /missing required/);
  }
  for (const id of ['comparison', 'assurance']) {
    const value = structuredClone(plan);
    delete value.families.home.conditions[id];
    assert.throws(() => verify(value), /conditional/);
    value.families.home.conditions[id] = { enabled: true, reason: 'test' };
    assert.throws(() => verify(value), /missing required/);
  }
  plan.families.home.conditions.resources.enabled = false;
  assert.throws(() => verify(plan), /resources|resource/);
});
test('版本列表完整模式的额外区块不可静默省略', () => {
  const compact = choices({ changelog: 'compact' }), full = choices({ changelog: 'complete' });
  const plan = planFor(ROOT, compact);
  pagePlan(ROOT, record('page-blocks:v1', plan), plan, compact);
  assert.throws(() => pagePlan(ROOT, record('page-blocks:v1', plan), plan, full), /missing/);
});

test('视觉选择需要有效来源、品牌决定和四个独立关键词', t => {
  const doc = v => record('visual-intent:v1', v);
  const root = scratch(t);
  const file = write(root, 'intent.md', doc(visual()));
  assert.match(run(ROOT, 'site_quality', ['--check-visual', file]), /validated/);
  for (const change of [v => v.keywords.pop(), v => v.keywords[1].term = v.keywords[0].term.toUpperCase(),
    v => v.keywords[1].application = '', v => v.brand.decision = '', v => v.selectionSource = '', v => v.mode = 'auto']) {
    const value = visual();
    change(value);
    assert.throws(() => visualIntent(doc(value)));
  }
  assert.throws(() => visualIntent(doc(visual()).repeat(2)), /exactly one/);
});
