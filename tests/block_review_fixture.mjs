// 合成站点专用于验证报告绑定，不作为任何真实站点的验收证据。
import path from 'node:path';
import { jsonBytes, sha256 } from '../scripts/io.mjs';
import { candidateInputs, families, systems, sha256Source, sha256Artifact } from '../scripts/audit_records.mjs';
import { candidateChecks } from '../scripts/audit_site.mjs';
import { localChecks, deferredChecks } from '../scripts/local_acceptance.mjs';
import { scaffold } from '../scripts/block_review.mjs';
import { blueprint, catalog } from '../scripts/site_quality.mjs';
import { site, write } from './helpers.mjs';

export const manifest = 'release/run/manifest.json';
export const record = (name, value) => `<!-- harness-${name} ${JSON.stringify(value)} -->\n`;
export const runtime = (method = 'plain-static', productionOrigin = 'https://www.acme.cn') => record('runtime:v2', {
  schemaVersion: 2, method, artifactPath: method === 'hugo' ? 'public' : 'dist', productionOrigin });
export const visual = () => ({ schemaVersion: 1, mode: 'draft-first', selectionSource: 'fixture',
  brand: { status: 'delegated', input: 'fixture', decision: 'test' },
  keywords: ['style', 'layout', 'graphics', 'color'].map(term => ({ term, dimension: term, application: 'fixture' })) });
export const readiness = () => ({ schemaVersion: 1, sourceDescription: { status: 'provided', text: 'test source from an isolated fixture' },
  followUpQuestions: [{ id: 'ask', status: 'answered', question: 'question', answer: 'answer' }],
  mustChange: [{ id: 'fix', status: 'resolved', location: 'home', issue: 'copy' }],
  previewAdjustments: [{ id: 'view', status: 'accepted', location: 'home', issue: 'review' }] });
export const choices = (extra = {}) => ({ schemaVersion: 1, families: {
  ...Object.fromEntries(families.map(id => [id, 'omit'])), home: 'compact', ...extra } });
export const outputs = () => ({ schemaVersion: 1, source: 'default', outputs:
  Object.fromEntries(systems.map((key, i) => [key, i < 3 ? 'adopt' : 'omit'])) });

export function planFor(root, selected, siteType = 'marketing') {
  const data = catalog(root), families = {};
  for (const [family, mode] of Object.entries(selected.families)) {
    if (mode === 'omit') continue;
    const spec = blueprint(data, siteType, family);
    const enabled = id => family === 'home' && ((siteType === 'marketing' && id === 'resources' &&
      ['articles', 'news', 'help-center'].some(k => selected.families[k] !== 'omit')) ||
      (siteType === 'corporate' && id === 'news' && selected.families.news !== 'omit'));
    const conditions = Object.fromEntries(spec.blocks.filter(b => b.requirement === 'conditional')
      .map(b => [b.id, { enabled: enabled(b.id), reason: 'fixture' }]));
    const blocks = spec.blocks.filter(b => b.requirement === 'required' || enabled(b.id) ||
      (b.requirement === 'complete' && mode === 'complete')).map(({ id, layout }) =>
      ({ id, layout, content: 'fixture content', media: 'illustration', mobile: 'stack' }));
    families[family] = { focus: spec.focus, conditions, blocks };
  }
  return { schemaVersion: 1, siteType, families };
}

export function implemented(t, origin, options = {}) {
  const root = site(t, options);
  const selected = choices(), plan = planFor(root, selected, options.siteType);
  write(root, 'docs/site/brief.md', 'Brief fixture');
  write(root, 'docs/site/structure.md', record('system-outputs:v1', outputs()) +
    record('page-families:v1', selected) + record('page-blocks:v1', plan));
  write(root, 'docs/site/content.md', record('content-readiness:v1', readiness()));
  write(root, 'docs/site/design.md', record('visual-intent:v1', visual()));
  write(root, 'docs/site/runtime.md', runtime(options.method, origin));
  write(root, 'index.html', '<head></head><main>Example</main>');
  return { root, plan };
}

export function bind(root, report) {
  report.inputs = candidateInputs(root)[0];
  report.source = { commit: null, sha256: sha256Source(root, 'dist') };
  report.artifact.sha256 = sha256Artifact(path.join(root, 'dist'));
  write(root, manifest, report);
}

export function saveReview(root, report, review) {
  const bytes = jsonBytes(review);
  write(root, 'release/run/block-review.json', bytes);
  report.checks.find(c => c.id === 'page-coverage').evidence = [{ path: 'block-review.json', sha256: sha256(bytes) }];
  write(root, manifest, report);
}

export function fixture(t, local = true, origin, options = {}) {
  const { root, plan } = implemented(t, origin, options);
  const languages = options.languages ?? ['en'];
  const coverage = languages.flatMap(language => plan.families.home.blocks.map(({ id }) => ({
    familyId: 'home', blockId: id, language, path: 'index.html', anchor: id + (options.multilingual ? '-' + language : ''),
  })));
  const html = '<main>' + languages.map(lang => `<section id="home-${lang}"></section>`).join('') +
    coverage.map(({ anchor }) => `<section id="${anchor}"><h2>Fixture heading</h2><p>Real text</p><figure><figcaption>Diagram</figcaption><div>Result</div></figure><a href="/details/">Details</a></section>`).join('') + '</main>';
  write(root, 'dist/index.html', html);
  for (const name of ['404.html', 'sitemap.xml', 'robots.txt']) write(root, 'dist/' + name, 'output');
  const ids = [...(local ? localChecks : candidateChecks), ...(options.multilingual ? ['multilingual'] : [])];
  const checks = ids.map(id => {
    write(root, 'release/run/' + id + '.txt', id);
    return { id, status: 'passed', environment: 'test', observation: 'fixture', evidence: [{ path: id + '.txt', sha256: sha256(id) }] };
  });
  const report = { status: 'passed', artifact: { path: 'dist' }, checks, remainingRisks: [], note: 'Unit fixture',
    build: { command: 'fixture', environment: 'test', exitCode: 0 } };
  let review;
  if (local) {
    Object.assign(report, { schemaVersion: 3, kind: 'local-acceptance', reportId: 'run', previewOrigin: 'http://localhost:1313',
      pages: languages.map(language => ({ familyId: 'home', path: 'index.html', language, anchor: 'home-' + language })),
      blockCoverage: coverage, contentMode: 'formal', deferred: deferredChecks.map(id => ({ id, reason: 'fixture' })) });
    review = scaffold(root, plan, coverage, path.join(root, 'dist'));
    Object.assign(review, { reviewer: 'fixture', method: 'user-manual', recordedAt: '2026-01-01' });
    for (const entry of review.entries) {
      entry.status = 'passed';
      entry.planDeviation = 'test only';
      for (const criterion of Object.values(entry.criteria)) criterion.observation = 'test only';
      for (const view of ['desktop', 'mobile']) entry.layout[view] = {
        evidence: 'visual-design.txt', viewport: view === 'desktop' ? '1440x900' : '390x844', observation: 'test only' };
    }
    saveReview(root, report, review);
  } else {
    Object.assign(report, { schemaVersion: 1, candidateId: 'run' });
    report.artifact.deploymentId = null;
  }
  bind(root, report);
  return { root, report, plan, review, html };
}
