import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { ROOT } from '../scripts/io.mjs';
import { tokens } from '../scripts/html.mjs';
import { COMMON_FILES } from '../scripts/harness_files.mjs';
import { collection, downloads, faq, navigation, pricing, url } from '../scripts/component_markup.mjs';
import { previewFiles, sampleData } from '../scripts/component_examples.mjs';
import { read, run, scratch, write } from './helpers.mjs';

test('双语参考页、数据和组件片段完整可复现，资源与链接真实存在', () => {
  assert.deepEqual(JSON.parse(run(ROOT, 'component_examples')), { changed: [], refreshed: false });
  for (const [name, content] of Object.entries(previewFiles())) {
    assert.ok(COMMON_FILES.includes(name));
    assert.equal(read(ROOT, name).replaceAll('\r\n', '\n'), content);
    if (!name.startsWith('examples/') || !name.endsWith('.html')) continue;
    for (const { attrs } of tokens(content)) {
      const file = (attrs?.href || attrs?.src)?.split('#')[0];
      if (file) assert.ok(fs.existsSync(path.resolve(ROOT, path.dirname(name), file)), name + ' ' + file);
    }
  }
});

function checkCards(html, data, mode) {
  const nodes = [...tokens(html)].filter(n => n.tag);
  const cards = nodes.filter(n => 'data-collection-item' in n.attrs);
  assert.equal(cards.length, 13);
  assert.deepEqual(JSON.parse(cards[0].attrs['data-tags']), data.collection.items[0].tags);
  assert.equal(nodes.filter(n => n.tag === 'select').length, mode === 'compact' ? 0 : 2);
  assert.equal(nodes.filter(n => n.attrs.class === 'wh-collection-cover').length, 13);
  assert.equal(nodes.find(n => n.tag === 'img').attrs.alt, data.collection.items[0].alt);
  assert.equal(nodes.filter(n => 'data-plan-price' in n.attrs).length, 6);
  assert.equal(nodes.filter(n => n.attrs.class === 'wh-release').length, 3);
  assert.equal(nodes.filter(n => n.tag === 'th' && n.attrs.scope === 'row').length, 3);
  assert.ok(html.includes(data.pricing.faq.items[0].answer));
  assert.doesNotMatch(html, /ZgotmplZ/);
}

for (const lang of ['zh-CN', 'en']) for (const mode of ['compact', 'complete']) {
  test('静态组件 ' + lang + ' ' + mode, () => {
    const data = sampleData(lang);
    data.collection.mode = mode;
    const html = navigation(data.navigation) + collection(data.collection) + pricing(data.pricing) + downloads(data.downloads);
    checkCards(html, data, mode);
    assert.match(html, /hreflang="zh-CN"/);
    assert.match(html, /<details/);
    data.navigation.languages.pop();
    assert.doesNotMatch(navigation(data.navigation), /hreflang/);
    assert.match(collection({ ...data.collection, items: [] }), /data-collection-empty>/);
  });
}
test('使用真实 Hugo 渲染双语组件和两种列表方式', t => {
  const root = scratch(t);
  write(root, 'hugo.toml', 'baseURL = "https://example.invalid/"\ndisableKinds = ["taxonomy", "term", "rss", "sitemap"]\n');
  fs.cpSync(path.join(ROOT, 'templates/components/hugo'), path.join(root, 'layouts/partials/components'), { recursive: true });
  write(root, 'content/_index.md', '---\ntitle: Components\n---\n');
  write(root, 'layouts/index.html', '{{ $data := dict }}{{ if ge hugo.Version "0.156.0" }}{{ $data = hugo.Data }}{{ else }}{{ $data = site.Data }}{{ end }}' +
    ['navigation', 'content-list', 'downloads', 'pricing'].map(name => `{{ partial "components/${name}.html" $data.component.${name === 'content-list' ? 'collection' : name} }}`).join(''));
  for (const lang of ['zh-CN', 'en']) for (const mode of ['compact', 'complete']) {
    const data = sampleData(lang);
    data.collection.mode = mode;
    write(root, 'data/component.json', data);
    const result = spawnSync('hugo', ['--source', root], { encoding: 'utf8' });
    if (result.error?.code === 'ENOENT') return t.skip('当前环境没有 Hugo');
    assert.equal(result.status, 0, result.stdout + result.stderr);
    checkCards(read(root, 'public/index.html'), data, mode);
  }
});

test('组件拒绝危险链接并转义正文', () => {
  for (const value of ['javascript:alert(1)', '//evil', 'data:text/html,x', '\\a', ' x', '\nx']) assert.throws(() => url(value));
  assert.match(faq({ title: '<test>', items: [{ question: '<script>', answer: 'a & b' }] }), /&lt;script&gt;.*a &amp; b/);
  const data = sampleData('zh-CN');
  data.collection.items[0].title = '<tag>';
  assert.match(collection(data.collection), /&lt;tag&gt;/);
  data.collection.items.push(data.collection.items[0]);
  assert.throws(() => collection(data.collection), /duplicate/);
});
test('单一免费方案按原样展示，周期和对比表必须完整', () => {
  const { pricing: data } = sampleData('en');
  assert.doesNotMatch(pricing({ label: 'Plans', plans: data.plans.slice(0, 1) }), /data-plan-price/);
  data.comparison.rows[0].values.pop();
  assert.throws(() => pricing(data), /comparison/);
  data.plans[0].prices.pop();
  assert.throws(() => pricing(data), /period/);
  data.defaultPeriod = 'other';
  assert.throws(() => pricing(data), /invalid/);
});

test('语言菜单响应 Escape、焦点离开、外部点击及链接选择', async () => {
  const events = {};
  const globals = {};
  const summary = { focus() { document.activeElement = summary; } };
  const link = { closest: () => link };
  const outside = {};
  const picker = {
    dataset: {}, open: true,
    querySelector: () => summary,
    contains: target => [picker, summary, link].includes(target),
    addEventListener: (name, fn) => { events[name] = fn; }
  };
  const document = {
    readyState: "complete", activeElement: link,
    querySelectorAll: selector => selector === "[data-wh-language]" ? [picker] : [],
    addEventListener: (name, fn) => { globals[name] = fn; }
  };
  vm.runInNewContext(read(ROOT, 'assets/website-base/interactions.js'), { document, setTimeout });
  let stopped = false;
  events.keydown({key:"Escape", preventDefault(){}, stopPropagation(){stopped=true;}});
  assert.equal(picker.open, false);
  assert.equal(stopped, true);
  assert.equal(document.activeElement, summary);
  picker.open = true;
  globals.pointerdown({target:outside});
  assert.equal(picker.open, false);
  picker.open = true;
  events.click({target:link, button:0});
  assert.equal(picker.open, false);
  picker.open = true;
  document.activeElement = outside;
  events.focusout({relatedTarget:outside});
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(picker.open, false);
});
