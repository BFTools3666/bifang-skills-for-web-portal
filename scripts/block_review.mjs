import path from 'node:path';
import { ROOT, check, cli, options, plain, readJson, readText, stat } from './io.mjs';
import { Document, hasControl, hasMedia, normalize } from './block_dom.mjs';
import { anchors } from './html.mjs';
import { blueprint, catalog, fields, marker, text, version } from './site_quality.mjs';
import { candidateInputs, parseRuntime, projectPath, reportId, sha256Artifact, sha256Source } from './audit_records.mjs';
import { localChecks, previewOrigin } from './local_acceptance.mjs';
import { audit } from './audit_site.mjs';

const views = ['desktop', 'mobile'];
const key = item => [item.familyId, item.blockId, item.language].join('/');
const planAt = root => marker(readText(path.join(root, 'docs/site/structure.md')), 'harness-page-blocks:v1');

function specsFor(root, plan) {
  const data = catalog(root), specs = new Map();
  for (const [family, spec] of Object.entries(plan.families)) {
    const ids = new Set(spec.blocks.map(b => b.id));
    for (const block of blueprint(data, plan.siteType, family).blocks) {
      if (ids.has(block.id)) specs.set(family + '/' + block.id, block.minimum);
    }
  }
  return entry => specs.get(entry.familyId + '/' + entry.blockId);
}

function safeFile(root, relative) {
  const file = projectPath(root, relative);
  check(stat(file).isFile(), 'review file missing: ' + relative);
  return file;
}

function documents(artifact) {
  const cache = new Map();
  return location => {
    const file = safeFile(artifact, location.path);
    if (!cache.has(file)) cache.set(file, new Document(readText(file)));
    const doc = cache.get(file);
    return { file, doc, scope: doc.anchor(location.anchor) };
  };
}

// 草稿只预填可定位的文字，观察记录和通过状态必须由实际审阅提供。
export function scaffold(root, plan, coverage, artifact = null) {
  const specs = specsFor(root, plan), load = documents(artifact);
  const entries = coverage.map(item => {
    const { familyId, blockId, language, anchor } = item;
    const scope = artifact ? load(item).scope : null;
    const criteria = Object.fromEntries(specs(item).map(({ id, kind }) => {
      const quote = scope ? [...scope.text(kind)].slice(0, 180).join('').trim() : '';
      return [id, { targets: quote ? [{ anchor, quote }] : [], observation: '' }];
    }));
    const layout = Object.fromEntries(views.map(view => [view, { evidence: '', viewport: '', observation: '' }]));
    return { familyId, blockId, language, status: 'not-run', criteria, layout, planDeviation: '' };
  });
  return { schemaVersion: 1, reviewer: '', method: '', recordedAt: '', entries };
}

export function reviewBlocks(root, artifact, plan, coverage, report, checks) {
  const bound = id => new Set(checks.filter(c => c.id === id).flatMap(c => c.evidence.map(e => e.path)));
  check(bound('page-coverage').has('block-review.json'), 'page-coverage requires bound block-review.json evidence');
  const value = readJson(safeFile(path.dirname(report), 'block-review.json'));
  fields(value, ['schemaVersion', 'reviewer', 'method', 'recordedAt', 'entries'], 'block review');
  version(value.schemaVersion, 'block review');
  for (const name of ['reviewer', 'recordedAt']) text(value[name], name);
  check(['browser', 'user-manual', 'mixed'].includes(value.method), 'block review requires actual browser or user-manual observations');
  const visual = bound('visual-design');
  const pending = new Map(coverage.map(e => [key(e), e]));
  const specs = specsFor(root, plan), load = documents(artifact);
  check(Array.isArray(value.entries), 'block review entries must be a list');
  for (const entry of value.entries) {
    fields(entry, ['familyId', 'blockId', 'language', 'status', 'criteria', 'layout', 'planDeviation'], 'block review entry');
    const label = key(entry), location = pending.get(label);
    check(location && ['familyId', 'blockId', 'language'].every(k => location[k] === entry[k]), 'block review entries must uniquely match blockCoverage');
    pending.delete(label);
    check(entry.status === 'passed', 'block review not passed: ' + label);
    const { file, doc, scope } = load(location);
    const rules = specs(entry);
    fields(entry.criteria, rules.map(c => c.id), 'minimum content criteria');
    for (const { id, kind } of rules) {
      const evidence = fields(entry.criteria[id], ['targets', 'observation'], 'criterion evidence');
      text(evidence.observation, 'actual minimum content observation');
      check(Array.isArray(evidence.targets) && evidence.targets.length, `minimum criterion requires actual targets: ${label}/${id}`);
      for (const target of evidence.targets) {
        fields(target, ['anchor', 'quote'], 'criterion target');
        const node = doc.anchor(text(target.anchor, 'target anchor'));
        check(node.within(scope) && !node.hidden, 'criterion target must be inside its visible block');
        const actual = node.text(kind);
        check(kind !== 'body' || actual, 'heading/link-only block cannot satisfy body: ' + label);
        check(actual.includes(normalize(text(target.quote, 'actual excerpt'))), `excerpt must occur in actual ${kind} content: ${label}`);
        if (kind === 'media') check(hasMedia(node, file, artifact), 'actual informative media required: ' + label);
        if (kind === 'control') check(hasControl(node), 'actual control required: ' + label);
      }
    }
    fields(entry.layout, views, 'layout review');
    for (const view of views) {
      const record = fields(entry.layout[view], ['evidence', 'viewport', 'observation'], 'layout observation');
      check(visual.has(record.evidence), 'desktop/mobile evidence must belong to bound visual-design evidence');
      safeFile(path.dirname(report), record.evidence);
      text(record.viewport, 'actual viewport');
      text(record.observation, 'actual layout observation');
    }
    text(entry.planDeviation, 'plan comparison: unchanged or actual adjustment and reason');
  }
  check(!pending.size, 'block review must cover all blocks and languages');
}

export function draftReport(root, id, origin) {
  check(typeof id === 'string' && reportId.test(id), 'invalid report ID');
  previewOrigin(origin);
  const result = audit(root, 'implemented');
  check(result.status === 'passed', result.checks.at(-1).observation);
  const profile = readJson(path.join(root, '.harness/site-profile.json'));
  const { artifactPath: output } = parseRuntime(readText(path.join(root, 'docs/site/runtime.md')), profile.method);
  const index = safeFile(root, output + '/index.html');
  const ids = anchors(readText(index));
  const report = { ...readJson(path.join(root, 'templates/local-acceptance.json')), reportId: id, previewOrigin: origin,
    status: 'not-run', pages: [], blockCoverage: [], inputs: candidateInputs(root)[0],
    source: { commit: null, sha256: sha256Source(root, output) }, artifact: { path: output, sha256: sha256Artifact(path.dirname(index)) } };
  const checks = [...localChecks].sort();
  if (profile.multilingual) checks.push('multilingual');
  report.checks = checks.map(id => ({ id, status: 'not-run', environment: '', observation: '', evidence: [] }));
  for (const [familyId, spec] of Object.entries(planAt(root).families)) {
    for (const language of profile.languages) {
      const home = familyId === 'home' && !profile.multilingual;
      const page = { familyId, language, path: home ? 'index.html' : null, anchor: null };
      report.pages.push(page);
      for (const { id: blockId } of spec.blocks) {
        report.blockCoverage.push({ ...page, blockId, anchor: home && ids.get(blockId) === 1 ? blockId : null });
      }
    }
  }
  return report;
}

if (import.meta.main) cli(() => {
  const args = options(['root', 'draft', 'scaffold', 'preview-origin']);
  const root = plain(args.root ?? ROOT);
  check(!!args.draft !== !!args.scaffold, 'choose --draft or --scaffold');
  if (args.draft) return draftReport(root, args.draft, args['preview-origin']);
  check(!args['preview-origin'], '--preview-origin requires --draft');
  const { artifact, blockCoverage } = readJson(args.scaffold);
  check(['dist', 'public'].includes(artifact.path) && blockCoverage?.length, '请先构建站点，生成报告草稿并核对 artifact.path 和 blockCoverage');
  for (const item of blockCoverage) check(item.path && item.anchor, '请核对 blockCoverage 中的实际 HTML 和锚点 ' + key(item));
  return scaffold(root, planAt(root), blockCoverage, path.dirname(safeFile(root, artifact.path + '/index.html')));
}, console.error);
