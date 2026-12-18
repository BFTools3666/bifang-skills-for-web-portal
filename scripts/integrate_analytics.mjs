import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, cli, decode, inside, jsonBytes, options, parseJson, plain, sha256, stat, writeChecked } from './io.mjs';
import { normalizeAnalytics } from './analytics_config.mjs';
import { renderRuntime } from './analytics_runtime.mjs';
import { normalizeProfile } from './site_profile.mjs';
import { validate } from './validate_harness.mjs';
import { exact } from './site_quality.mjs';
import { identity } from './audit_records.mjs';

export const start = '<!-- harness:analytics:start -->', end = '<!-- harness:analytics:end -->';
const manifestName = '.harness/analytics-integration.json';
const nested = new Set(['.agents', '.codex', '.git', '.harness', 'node_modules']);
const excluded = new Set([...nested, 'dist', 'docs', 'examples', 'playwright-report', 'public', 'release',
  'scripts', 'templates', 'test-results', 'tests']);
const scripts = { hugo: 'static/harness/analytics.js', 'plain-static': 'assets/harness/analytics.js' };
const bytes = file => stat(plain(file)) ? fs.readFileSync(file) : null;
const relative = (root, file) => path.relative(root, file).split(path.sep).join('/');
const marked = data => data.includes(start) || data.includes(end);

function entryPath(root, value, method, missing = false) {
  check(typeof value === 'string' && value.trim() && !path.isAbsolute(value), 'entry must be project-relative');
  const file = plain(path.resolve(root, value));
  check(inside(root, file), 'entry escapes the project root');
  check(/\.html$/i.test(file) && (stat(file)?.isFile() || (missing && !stat(file))), 'entry must be an existing regular HTML file');
  const name = relative(root, file), parts = name.split('/');
  if (method === 'hugo') check(name.startsWith('layouts/'), 'Hugo entries must be shared HTML templates under layouts/');
  else check(!excluded.has(parts[0].toLowerCase()) && !parts.slice(0, -1).some(p => nested.has(p.toLowerCase())),
    'static entry must be a public source HTML page, outside engineering/output directories');
  return name;
}

function resolveEntries(root, entries, method) {
  check(entries?.length, 'at least one explicit --entry is required');
  const names = entries.map(name => entryPath(root, name, method)).sort();
  check(new Set(names).size === names.length, 'entries must not contain duplicates');
  check(new Set(names.map(name => identity(path.join(root, name)))).size === names.length,
    'entries must not resolve to the same physical file');
  return names;
}

function sourceFiles(root, method) {
  const base = plain(method === 'hugo' ? path.join(root, 'layouts') : root);
  const files = [];
  function visit(dir) {
    const skip = dir === root ? excluded : nested;
    for (const item of fs.readdirSync(dir, { withFileTypes: true })) {
      if (skip.has(item.name.toLowerCase())) continue;
      const file = plain(path.join(dir, item.name));
      if (item.isDirectory()) visit(file);
      else if (item.isFile() && /\.html$/i.test(item.name)) files.push(relative(root, file));
    }
  }
  if (stat(base)) visit(base);
  return files.sort();
}

function coverage(root, method, names, owned, inspecting) {
  const files = sourceFiles(root, method);
  const uncovered = files.filter(file => !names.includes(file));
  const orphaned = uncovered.filter(file => !owned.includes(file) && marked(bytes(path.join(root, file))));
  check(!orphaned.length, (inspecting ? 'analytics markers exist outside the manifest: ' :
    'unowned analytics markers exist outside the integration manifest: ') + orphaned.join(', '));
  check(method !== 'plain-static' || !uncovered.length, (inspecting ? 'public HTML pages are missing from the integration manifest: ' :
    'explicit entries must cover all public HTML pages: ') + uncovered.join(', '));
  return files;
}

export function markerBlock(entry, method, newline = '\n') {
  const ref = method === 'hugo' ? '{{ "harness/analytics.js" | relURL }}'
    : '../'.repeat(entry.split('/').length - 1) + scripts[method];
  return [start, `<script defer src="${ref}"></script>`, end].join(newline);
}

function executable(prefix) {
  if (prefix.lastIndexOf('<!--') > prefix.lastIndexOf('-->')) return false;
  const depths = {};
  for (const [raw, close, tag] of prefix.toLowerCase().matchAll(/<(\/?)(template|noscript|script|style|textarea|title)\b[^>]*>/g)) {
    if (!raw.endsWith('/>')) depths[tag] = Math.max(0, (depths[tag] ?? 0) + (close ? -1 : 1));
  }
  return !Object.values(depths).some(Boolean);
}

// 标记只含 ASCII。按单字节偏移拼接，保留原入口的编码、BOM、换行和非受管区域。
export function updateEntry(original, name, method) {
  const html = original.toString('latin1');
  const open = [...html.matchAll(/<head(?:\s[^>]*)?>/gi)], close = [...html.matchAll(/<\/head\s*>/gi)];
  check(open.length === 1 && close.length === 1 && open[0].index + open[0][0].length <= close[0].index,
    'entry must contain exactly one well-formed head element: ' + name);
  const newline = html.includes('\r\n') ? '\r\n' : '\n';
  const block = markerBlock(name, method, newline);
  let from = close[0].index, to = from, insertion = block;
  if (marked(html)) {
    from = html.indexOf(start);
    to = html.indexOf(end) + end.length;
    check(from >= open[0].index + open[0][0].length && from === html.lastIndexOf(start) &&
      from < html.indexOf(end) && html.indexOf(end) === html.lastIndexOf(end) && to <= close[0].index,
      'analytics marker conflict in ' + name);
  } else insertion = (/[\n\r]/.test(html[from - 1]) ? '' : newline) + block + newline;
  check(executable(html.slice(0, from)), 'analytics marker is inside a non-executable context in ' + name);
  return Buffer.concat([original.subarray(0, from), Buffer.from(insertion), original.subarray(to)]);
}

function readManifest(raw, hash) {
  if (!raw) return ['not-installed', null];
  try {
    const value = parseJson(decode(raw));
    const { entries, method } = value;
    if (exact(value, ['schemaVersion', 'status', 'analyticsSha256', 'method', 'entries', 'managedScript', 'markerVersion']) &&
      value.schemaVersion === 1 && value.status === 'installed' && value.markerVersion === 1 &&
      /^[a-f0-9]{64}$/.test(value.analyticsSha256) && Object.hasOwn(scripts, method) && value.managedScript === scripts[method] &&
      Array.isArray(entries) && entries.length && entries.every(e => typeof e === 'string' && e) &&
      equal(entries, [...new Set(entries)].sort())) return [hash === value.analyticsSha256 ? 'current' : 'stale', value];
  } catch { /* 无法解析的清单不授予脚本所有权。 */ }
  return ['invalid', null];
}

function inputs(root) {
  const profile = bytes(path.join(root, '.harness/site-profile.json'));
  const { status, method } = normalizeProfile(parseJson(decode(profile)));
  check(status === 'configured', 'analytics integration requires a configured site profile');
  const config = bytes(path.join(root, '.harness/analytics.json'));
  const runtime = renderRuntime(normalizeAnalytics(parseJson(decode(config))));
  const analyticsSha256 = sha256(config);
  const previous = bytes(path.join(root, manifestName));
  const [priorIntegration, prior] = readManifest(previous, analyticsSha256);
  return { profile, config, runtime, method, analyticsSha256, previous, priorIntegration, prior, managedScript: scripts[method] };
}

export function inspectIntegration(directory) {
  try {
    const root = plain(directory);
    const { prior, priorIntegration, method, managedScript, runtime, analyticsSha256 } = inputs(root);
    if (!prior) return { status: priorIntegration, errors: priorIntegration === 'invalid' ? ['analytics integration manifest is invalid'] : [] };
    const { entries } = prior;
    const errors = [];
    try {
      check(prior.method === method, 'manifest method differs from site profile');
      const script = bytes(path.join(root, managedScript));
      check(script, 'managed analytics script is missing');
      check(priorIntegration !== 'current' || runtime.equals(script), 'managed analytics script differs from current configuration');
      coverage(root, method, entries, [], true);
      for (const file of resolveEntries(root, entries, method)) {
        const raw = bytes(path.join(root, file));
        if (!updateEntry(raw, file, method).equals(raw)) errors.push('analytics marker is not current in ' + file);
      }
    } catch (error) { errors.push(error.message); }
    return { status: errors.length ? 'invalid' : priorIntegration, errors, method, analyticsSha256, entries, managedScript };
  } catch (error) { return { status: 'invalid', errors: [error.message] }; }
}

export function integrate(directory, requested, apply = false) {
  const root = plain(directory);
  const errors = validate(root);
  check(!errors.length, 'invalid project: ' + errors.join('; '));
  check(JSON.parse(bytes(path.join(root, 'harness.json'))).kind === 'project', 'analytics integration is only available in a downstream project');
  const { method, profile, config, priorIntegration, prior, analyticsSha256, managedScript, previous, runtime } = inputs(root);
  const entries = resolveEntries(root, requested, method);
  check(priorIntegration !== 'invalid', 'existing analytics integration manifest is invalid; inspect it before replacement');
  check(!prior || prior.method === method, 'site method changed; remove the previous managed integration explicitly');
  const owned = prior?.entries ?? [], removedEntries = owned.filter(e => !entries.includes(e));
  for (const name of removedEntries) {
    const file = entryPath(root, name, method, true);
    check(method === 'plain-static' && !stat(path.join(root, file)), 'entries must retain previously managed pages: ' + name);
  }
  const files = coverage(root, method, entries, owned, false);
  const manifest = { schemaVersion: 1, status: 'installed', analyticsSha256, method, entries, managedScript, markerVersion: 1 };
  const plan = [], adoptedCopiedEntries = [];
  const stage = (name, before, after) => {
    if (!before?.equals(after)) plan.push({ name, target: path.join(root, name), before, after });
  };
  const script = bytes(path.join(root, managedScript));
  check(prior || !script || script.equals(runtime), 'existing analytics script has no managed manifest; refusing overwrite');
  stage(managedScript, script, runtime);
  for (const name of entries) {
    const before = bytes(path.join(root, name));
    const after = updateEntry(before, name, method);
    if (!owned.includes(name) && marked(before)) {
      const copied = before.subarray(before.indexOf(start), before.indexOf(end) + end.length).toString();
      check(method === 'plain-static' && owned.some(e => ['\n', '\r\n'].some(n => copied === markerBlock(e, method, n))),
        `unowned analytics marker in ${name}; copied block is not an exact managed match`);
      adoptedCopiedEntries.push(name);
    }
    stage(name, before, after);
  }
  stage(manifestName, previous, jsonBytes(manifest));
  if (apply) {
    function current() {
      check(profile.equals(bytes(path.join(root, '.harness/site-profile.json'))) && config.equals(bytes(path.join(root, '.harness/analytics.json'))),
        'site profile or analytics configuration changed during integration');
      check(equal(files, sourceFiles(root, method)), 'source HTML inventory changed during integration');
    }
    current();
    for (const item of plan) check(equal(bytes(item.target), item.before), 'target changed during planning: ' + item.name);
    // 脚本先于页面发布，清单最后写入，写完按实际文件复核。
    for (const item of plan) {
      current();
      fs.mkdirSync(plain(path.dirname(item.target)), { recursive: true });
      writeChecked(item.target, item.after, item.before);
    }
    current();
    const inspection = inspectIntegration(root);
    check(inspection.status === 'current', 'analytics integration did not remain current after apply: ' + inspection.errors.join('; '));
  }
  return { status: apply ? 'installed' : 'preview', priorIntegration, analyticsSha256, method, entries,
    managedScript, changes: plan.map(item => item.name), adoptedCopiedEntries, removedEntries,
    networkRequestsByCommand: false, providerDelivery: 'not-checked' };
}

if (import.meta.main) cli(() => {
  const args = options(['project-root'], ['apply'], ['entry']);
  return integrate(args['project-root'] ?? ROOT, args.entry, args.apply);
}, console.error);
