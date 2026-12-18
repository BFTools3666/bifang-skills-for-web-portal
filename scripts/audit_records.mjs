// 阶段检查、本地验收和快照共用同一组路径约束、结构化事实及目录摘要。
import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { check, inside, plain, readText, sha256, stat } from './io.mjs';
import { exact, marker } from './site_quality.mjs';
import { origin } from './analytics_config.mjs';

export const systems = ['notFound', 'sitemap', 'robots', 'feed', 'search', 'pwa', 'securityTxt', 'adsTxt', 'extraErrorPages'];
export const families = ['home', 'products-services', 'about', 'contact', 'faq', 'careers', 'privacy', 'terms',
  'submission-result', 'features', 'pricing', 'articles', 'case-studies', 'news', 'partners', 'help-center', 'downloads', 'changelog'];
export const inputFiles = { siteProfileSha256: '.harness/site-profile.json', analyticsSha256: '.harness/analytics.json',
  structureSha256: 'docs/site/structure.md', runtimeSha256: 'docs/site/runtime.md' };
export const hex64 = /^[a-f0-9]{64}$/;
export const reportId = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$/;
export const nonempty = value => typeof value === 'string' && !!value.trim();

export function posixParts(relative) {
  check(nonempty(relative) && !/[\\:\x00-\x1f]/.test(relative), 'path must be a nonempty project-relative POSIX path');
  const parts = relative.split('/');
  check(parts.every(p => !['', '.', '..'].includes(p)), 'path must stay within the project without aliases');
  return parts;
}

export function projectPath(root, relative, mustExist = true) {
  const file = plain(path.join(root, ...posixParts(relative)));
  check(inside(root, file), 'path escapes the project');
  check(!mustExist || stat(file), 'path does not exist: ' + relative);
  return file;
}

export function parseSystemOutputs(doc, structure) {
  const value = marker(doc, 'harness-system-outputs:v1');
  check(exact(value, ['schemaVersion', 'source', 'outputs']), 'system outputs require only schemaVersion, source and outputs');
  check(value.schemaVersion === 1, 'system outputs schemaVersion 1 required');
  check(['default', 'user'].includes(value.source), 'system outputs source must be default or user');
  check(exact(value.outputs, systems), 'system outputs must contain the exact supported output IDs');
  for (const key of systems) {
    check(['adopt', 'omit'].includes(value.outputs[key]), 'each system output decision must be adopt or omit');
    const expected = structure === 'multi-page' && ['notFound', 'sitemap', 'robots'].includes(key) ? 'adopt' : 'omit';
    check(value.source !== 'default' || value.outputs[key] === expected, 'default system outputs do not match the configured pageStructure');
  }
  return value;
}

export function parsePageFamilies(doc) {
  const value = marker(doc, 'harness-page-families:v1');
  check(exact(value, ['schemaVersion', 'families']), 'page families require only schemaVersion and families');
  check(value.schemaVersion === 1, 'page families schemaVersion 1 required');
  check(exact(value.families, families), 'page families must contain the exact supported family IDs');
  check(Object.values(value.families).every(v => ['omit', 'compact', 'complete'].includes(v)),
    'each page family choice must be omit, compact or complete');
  check(value.families.home !== 'omit', 'home page family must not be omitted');
  return value;
}

export function parseContentReadiness(doc) {
  const value = marker(doc, 'harness-content-readiness:v1');
  const statuses = { followUpQuestions: ['open', 'answered', 'not-applicable'],
    mustChange: ['open', 'resolved', 'removed'], previewAdjustments: ['open', 'resolved', 'accepted'] };
  check(exact(value, ['schemaVersion', 'sourceDescription', ...Object.keys(statuses)]),
    'content readiness must contain the exact supported fields');
  check(value.schemaVersion === 1, 'content readiness schemaVersion 1 required');
  const source = value.sourceDescription;
  check(exact(source, ['status', 'text']), 'sourceDescription requires only status and text');
  check(source.status === 'provided' && nonempty(source.text) && [...source.text.trim()].length >= 8,
    'sourceDescription requires status provided and at least 8 nonblank characters');
  source.text = source.text.trim();
  const ids = new Set();
  for (const [key, choices] of Object.entries(statuses)) {
    const questions = key === 'followUpQuestions';
    const fields = questions ? ['question', 'answer'] : ['location', 'issue'];
    check(Array.isArray(value[key]) && value[key].length, `content readiness ${key} must be a nonempty list`);
    for (const item of value[key]) {
      check(exact(item, ['id', 'status', ...fields]), `each content readiness ${key} item must contain the exact supported fields`);
      check(typeof item.id === 'string' && /^[a-z][a-z0-9-]{0,63}$/.test(item.id) && !ids.has(item.id),
        'content readiness IDs must be globally unique lowercase ASCII identifiers');
      ids.add(item.id);
      check(choices.includes(item.status), `content readiness ${key} has an unsupported status`);
      if (questions) {
        check(nonempty(item.question), 'each follow-up question requires nonempty question text');
        check(typeof item.answer === 'string', 'each follow-up answer must be a string');
        check(item.status === 'open' || nonempty(item.answer), `follow-up status ${item.status} requires a nonempty answer`);
      } else check(nonempty(item.location) && nonempty(item.issue), `each content readiness ${key} item requires location and issue`);
      for (const field of fields) item[field] = item[field].trim();
    }
  }
  return value;
}

export function parseRuntime(doc, method) {
  const value = marker(doc, 'harness-runtime:v2');
  check(exact(value, ['schemaVersion', 'method', 'artifactPath', 'productionOrigin']),
    'runtime facts require only schemaVersion, method, artifactPath and productionOrigin');
  check(value.schemaVersion === 2, 'runtime facts schemaVersion 2 required');
  check(['hugo', 'plain-static'].includes(method) && value.method === method, 'runtime facts method must match the configured site method');
  const expected = method === 'hugo' ? 'public' : 'dist';
  check(value.artifactPath === expected, `runtime artifactPath for ${method} must be ${expected}`);
  if (value.productionOrigin !== null) value.productionOrigin = origin(value.productionOrigin);
  return value;
}

export function siteDocument(root, name, template = name) {
  const relative = 'docs/site/' + name + '.md';
  const file = projectPath(root, relative);
  check(stat(file).isFile(), 'not a regular file: ' + relative);
  const doc = readText(file);
  check(doc.trim(), 'empty site document: ' + relative);
  check(doc.trim() !== readText(projectPath(root, 'templates/' + template + '.md')).trim(),
    'site document is still the unfilled template: ' + relative);
  return doc;
}

export function inventory(root, artifact = null) {
  check(stat(plain(root))?.isDirectory(), 'missing directory: ' + root);
  const excluded = new Set(['.git', 'release', 'node_modules', 'test-results', 'playwright-report', artifact]);
  const files = [];
  function visit(dir, prefix) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const relative = prefix + entry.name;
      if (artifact !== null && excluded.has(relative)) continue;
      const file = plain(path.join(dir, entry.name));
      if (entry.isDirectory()) visit(file, relative + '/');
      else {
        check(entry.isFile(), 'not a regular file: ' + file);
        files.push([relative, sha256(fs.readFileSync(file))]);
      }
    }
  }
  visit(root, '');
  return Object.fromEntries(files);
}

// 按 UTF-8 路径排序，原始摘要前后各一个 NUL。与已存档基线的编码保持一致。
export function digest(files) {
  const hash = createHash('sha256');
  for (const key of Object.keys(files).sort((a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)))) {
    hash.update(key).update('\0').update(Buffer.from(files[key], 'hex')).update('\0');
  }
  return hash.digest('hex');
}
export function sha256Artifact(file) {
  if (stat(plain(file))?.isFile()) return sha256(fs.readFileSync(file));
  const files = inventory(file);
  check(Object.keys(files).length, 'candidate artifact directory must contain at least one file');
  return digest(files);
}
export function sha256Source(root, artifact) {
  posixParts(artifact);
  const files = inventory(root, artifact);
  check(Object.keys(files).length, 'source inventory must contain at least one file');
  return digest(files);
}
export function identity(file) {
  const info = fs.lstatSync(plain(file), { bigint: true });
  check(info.isFile(), 'not a regular file: ' + file);
  return info.dev + ':' + info.ino;
}
export function candidateInputs(root) {
  const hashes = {}, ids = {};
  for (const [key, relative] of Object.entries(inputFiles)) {
    const file = projectPath(root, relative);
    ids[key] = identity(file);
    hashes[key] = sha256(fs.readFileSync(file));
  }
  return [hashes, ids];
}

export function checkOutputs(profile, files, systems, label) {
  const localized = name => files.has(name) || (profile.multilingual && profile.languages.some(l => files.has(l.toLowerCase() + '/' + name)));
  const outputs = { notFound: localized('404.html'), sitemap: localized('sitemap.xml'), robots: files.has('robots.txt') };
  for (const [id, present] of Object.entries(outputs)) {
    const required = systems.outputs[id] === 'adopt';
    check(required === present, `${label} system output ${id} must be ${required ? 'present' : 'absent'} according to structure.md`);
  }
}
