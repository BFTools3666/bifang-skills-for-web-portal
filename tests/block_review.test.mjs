import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { audit } from '../scripts/audit_site.mjs';
import { Document, hasControl, hasMedia } from '../scripts/block_dom.mjs';
import { anchors } from '../scripts/html.mjs';
import { bind, fixture, manifest, saveReview } from './block_review_fixture.mjs';
import { read, run, scratch, write } from './helpers.mjs';

test('实际报告草稿绑定源和产物字节，复核脚手架不生成通过结论', t => {
  const { root, report } = fixture(t);
  const before = read(root, manifest);
  const draft = JSON.parse(run(root, 'block_review', ['--draft', 'run', '--preview-origin', report.previewOrigin]));
  assert.equal(draft.status, 'not-run');
  assert.deepEqual(draft.inputs, report.inputs);
  assert.deepEqual(draft.source, report.source);
  assert.deepEqual(draft.artifact, report.artifact);
  assert.deepEqual(draft.blockCoverage, report.blockCoverage);
  const value = JSON.parse(run(root, 'block_review', ['--scaffold', path.join(root, manifest)]));
  assert.ok(value.entries.every(e => e.status === 'not-run' && !e.planDeviation && !e.layout.mobile.evidence));
  assert.equal(read(root, manifest), before);
  draft.blockCoverage[0].anchor = null;
  const file = write(scratch(t), 'test.json', draft);
  assert.match(run(root, 'block_review', ['--scaffold', file], 1), /blockCoverage/);
});

test('无效摘录、跨区块借文、缺项和未绑定移动端证据不能通过', t => {
  const { root, report, review } = fixture(t);
  const first = v => v.entries[0], criterion = v => Object.values(first(v).criteria)[0];
  for (const change of [v => v.entries.pop(), v => v.entries.push(first(v)), v => first(v).criteria = {},
    v => first(v).status = 'not-run', v => first(v).layout.mobile.evidence = 'unbound.png', v => first(v).planDeviation = '',
    v => criterion(v).observation = '', v => criterion(v).targets = [], v => criterion(v).targets[0].quote = 'absent',
    v => criterion(v).targets[0].anchor = report.blockCoverage[1].anchor, v => v.method = 'draft']) {
    const value = structuredClone(review);
    change(value);
    saveReview(root, report, value);
    assert.equal(audit(root, 'local', manifest).status, 'failed', String(change));
  }
  report.checks.find(i => i.id === 'page-coverage').evidence = [{ path: 'page-coverage.txt', sha256: '0'.repeat(64) }];
  write(root, manifest, report);
  assert.equal(audit(root, 'local', manifest).status, 'failed');
});

test('正文、控件和媒体必须出现在可见区块，隐藏正文不计入', t => {
  const { root, report, html } = fixture(t);
  for (const value of [html.replaceAll('<p>', '<p hidden>').replaceAll('<figure>', '<figure aria-hidden="true">'),
    html.replaceAll('figure>', 'div>'), html.replaceAll('href="/details/"', 'href="#"')]) {
    write(root, 'dist/index.html', value);
    bind(root, report);
    assert.equal(audit(root, 'local', manifest).status, 'failed');
  }
});

test('静态解析忽略伪锚点、标题内子节点、隐藏文本及空控件', () => {
  const source = '<!--<a id="id">--><script>"<p id=id>"</script><section id="id"><h1 aria-label="wrong"><b id="title">A &amp; B</b></h1>' +
    '<nav>nav</nav><a href="#">No</a><input type="hidden"><span style="DISPLAY: none !important">hide</span></section>';
  const doc = new Document(source), node = doc.anchor('id');
  assert.equal(anchors(source).get('id'), 1);
  assert.equal(node.text('heading'), 'A & B');
  assert.equal(node.text('body'), '');
  assert.equal(doc.anchor('title').text('body'), '');
  assert.ok(!hasControl(node));
  assert.throws(() => new Document(source + source).anchor('id'));
});
test('媒体替代文本与真实文件必须同时存在', t => {
  const root = scratch(t), page = write(root, 'index.html', '');
  const media = content => hasMedia(new Document('<section id="id">' + content + '</section>').anchor('id'), page, root);
  assert.equal(media('<img src="image.svg" alt="diagram">'), false);
  write(root, 'image.svg', '<svg/>');
  assert.equal(media('<img src="image.svg" alt="diagram">'), true);
  assert.equal(media('<img src="image.svg" alt="">'), false);
  assert.equal(media('<svg aria-label="result"><path/></svg>'), true);
  assert.equal(media('<video><source src="/movie.webm"></video>'), true);
});

test('文章导语仅以可见的标题文本满足标题标准', () => {
  const heading = html => new Document('<section id="intro">' + html + '</section>').anchor('intro').text('heading');
  assert.equal(heading('<h1>博客<span hidden>隐藏</span></h1>'), '博客');
  for (const html of ['<p>博客</p>', '<h1 hidden>博客</h1>', '<h1 aria-label="博客"></h1>', '<h1><span style="display:none">博客</span></h1>']) {
    assert.equal(heading(html), '');
  }
});
