// 逐阶段检查工程事实。候选报告与本地报告共用内容和证据校验，准入条件分别检查。
import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, decode, inside, options, parseJson, plain, readJson, readText, sha256, stat } from './io.mjs';
import { validate } from './validate_harness.mjs';
import { contentGate, demoRegistry, exact, pagePlan, visualIntent } from './site_quality.mjs';
import { candidateInputs, checkOutputs, digest, hex64, identity, inventory, nonempty, parseContentReadiness,
  parsePageFamilies, parseRuntime, parseSystemOutputs, projectPath, reportId, sha256Artifact, sha256Source, siteDocument } from './audit_records.mjs';
import { checkLocal, localChecks, previewOrigin } from './local_acceptance.mjs';
import { inspectIntegration } from './integrate_analytics.mjs';
import { placeholderErrors } from './artifact_content.mjs';

export const candidateChecks = ['content', 'navigation', 'responsive', 'accessibility', 'seo',
  'system-outputs', 'analytics', 'performance', 'build', 'module-components', 'delivery'];

function evidence(manifest, checks, multilingual, local) {
  const label = local ? 'local' : 'candidate';
  const required = new Set(local ? localChecks : candidateChecks);
  if (multilingual) required.add('multilingual');
  check(Array.isArray(checks) && checks.length, label + ' checks must be a nonempty list');
  const seen = new Set(), claimed = new Set([identity(manifest)]), snapshots = [];
  for (const item of checks) {
    check(exact(item, ['id', 'status', 'environment', 'observation', 'evidence']), label + ' check requires the exact supported fields');
    const { id, status } = item;
    check(typeof id === 'string' && /^[a-z][a-z0-9-]{0,63}$/.test(id) && !seen.has(id) && (!local || required.has(id)),
      label + ' check IDs must be unique lowercase ASCII identifiers');
    seen.add(id);
    check(status === 'passed' || (!local && status === 'not-applicable'), label + ' check is not complete: ' + id);
    if (status === 'passed') required.delete(id);
    for (const key of ['environment', 'observation']) check(nonempty(item[key]), `${label} check lacks ${key}: ${id}`);
    check(Array.isArray(item.evidence) && (status !== 'passed' || item.evidence.length), label + ' check requires evidence: ' + id);
    for (const entry of item.evidence) {
      check(exact(entry, ['path', 'sha256']), label + ' evidence requires path and sha256: ' + id);
      const file = projectPath(path.dirname(manifest), entry.path);
      const fileId = identity(file);
      check(!claimed.has(fileId), label + ' evidence must be unique and separate: ' + id);
      claimed.add(fileId);
      const bytes = fs.readFileSync(file);
      check(bytes.length, label + ' evidence must be nonempty: ' + id);
      check(sha256(bytes) === entry.sha256, label + ' evidence sha256 does not match: ' + id);
      snapshots.push([file, fileId, entry.sha256]);
    }
  }
  check(!required.size, label + ' lacks passed required checks: ' + [...required].sort().join(', '));
  return snapshots;
}

function reportPath(root, requested, local) {
  if (!requested) {
    check(!local, 'local stage requires explicit --candidate release/<report-id>/manifest.json');
    const release = plain(path.join(root, 'release'));
    const matches = (stat(release)?.isDirectory() ? fs.readdirSync(release, { withFileTypes: true }) : [])
      .filter(entry => entry.isDirectory()).map(entry => path.join(release, entry.name, 'manifest.json')).filter(file => stat(file));
    check(matches.length === 1, 'candidate stage requires --candidate or exactly one release/*/manifest.json');
    requested = matches[0];
  }
  const file = plain(path.resolve(root, requested));
  check(inside(root, file) && path.basename(file) === 'manifest.json' && path.dirname(path.dirname(file)) === path.join(root, 'release'),
    local ? 'local report must use release/<report-id>/manifest.json' : 'candidate manifest must use release/<candidate-id>/manifest.json');
  return file;
}

function verifyReport(root, file, local, { profile, runtime, readiness, content, plan, systems, publication }) {
  const label = local ? 'local' : 'candidate';
  const fileId = identity(file), raw = fs.readFileSync(file);
  const report = parseJson(decode(raw));
  const keys = ['schemaVersion', 'status', 'source', 'inputs', 'build', 'artifact', 'checks', 'remainingRisks', 'note'];
  if (local) {
    check(report?.schemaVersion === 3, 'local report requires schemaVersion 3 with actual block review; use block_review.mjs --draft');
    keys.push('kind', 'reportId', 'previewOrigin', 'pages', 'deferred', 'contentMode', 'blockCoverage');
    check(report.kind === 'local-acceptance' && report.status === 'passed', 'local report requires kind local-acceptance and status passed');
    check(['demo', 'formal'].includes(report.contentMode), 'local contentMode must be demo or formal');
  } else {
    check(runtime.productionOrigin, 'candidate stage requires a non-null runtime productionOrigin');
    check(report?.schemaVersion === 1, 'candidate manifest schemaVersion 1 required');
    keys.push('candidateId');
  }
  check(exact(report, keys), label + ' manifest must contain the exact supported fields');
  const id = local ? report.reportId : report.candidateId;
  check(reportId.test(id) && id === path.basename(path.dirname(file)), label + ' ID must be safe and match its release directory');
  check(report.status === 'passed', label + ' status must be passed');
  check(nonempty(report.note), label + ' note must be a nonempty string');
  const preview = local ? previewOrigin(report.previewOrigin) : null;
  const [registry, contacts] = local ? contentGate(root, content, readiness, report.contentMode) : publication;
  const { build, artifact, source } = report;
  check(exact(build, ['command', 'environment', 'exitCode']) && nonempty(build.command) && nonempty(build.environment) && build.exitCode === 0,
    label + ' build requires command, environment and exitCode 0');
  const inputs = candidateInputs(root);
  check(equal(report.inputs, inputs[0]), label + ' inputs are stale or incomplete');
  check(exact(artifact, local ? ['path', 'sha256'] : ['path', 'sha256', 'deploymentId']), label + ' artifact must contain the exact supported fields');
  check(local || artifact.deploymentId === null || nonempty(artifact.deploymentId), 'candidate artifact deploymentId must be null or a nonempty string');
  check(artifact.path === runtime.artifactPath, label + ' artifact path must match runtime artifactPath');
  const output = projectPath(root, artifact.path);
  check(stat(output).isDirectory() && stat(plain(path.join(output, 'index.html')))?.isFile(), label + ' artifact requires a directory with root index.html');
  const files = inventory(output);
  check(digest(files) === artifact.sha256, label + ' artifact sha256 does not match current bytes');
  checkOutputs(profile, new Set(Object.keys(files)), systems, label);
  const issues = placeholderErrors(output, preview, contacts);
  check(!issues.length, issues.join('; '));
  check(exact(source, ['commit', 'sha256']), label + ' source requires only commit and sha256');
  check(source.commit === null || (typeof source.commit === 'string' && /^[a-f0-9]{7,64}$/i.test(source.commit)),
    label + ' source commit must be null or a hexadecimal revision');
  check(hex64.test(source.sha256) && sha256Source(root, artifact.path) === source.sha256, label + ' source sha256 does not match current project inputs');
  const logs = evidence(file, report.checks, profile.multilingual, local);
  if (local) checkLocal(root, output, report, file, plan, profile, registry);
  check(Array.isArray(report.remainingRisks) && report.remainingRisks.every(nonempty), label + ' remainingRisks must be a string list');

  // 长时间检查后复读文件身份和摘要，拒绝在检查期间换过的输入或证据。
  check(equal(candidateInputs(root), inputs), label + ' inputs changed during audit');
  check(sha256Artifact(output) === artifact.sha256, label + ' artifact changed during audit');
  check(sha256Source(root, artifact.path) === source.sha256, label + ' source changed during audit');
  for (const [entry, id, hash] of logs) {
    check(identity(entry) === id && sha256(fs.readFileSync(entry)) === hash, label + ' evidence changed during audit');
  }
  check(identity(file) === fileId && raw.equals(fs.readFileSync(file)), label + ' manifest changed during audit');
  const retained = registry.items.filter(e => e.status === 'simulated').map(e => e.id);
  if (!retained.length) return '';
  return (report.contentMode === 'demo' ? '; Demo content remains: ' :
    `; retained simulated content by explicit ${local ? 'acceptance' : 'publication'} exception: `) + retained.join(', ');
}

function implementation(root, profile, analytics) {
  visualIntent(siteDocument(root, 'design'));
  const runtime = parseRuntime(siteDocument(root, 'runtime'), profile.method);
  check(!runtime.productionOrigin || !analytics.enabled || analytics.productionOrigins.includes(runtime.productionOrigin),
    'runtime productionOrigin must be listed in analytics productionOrigins');
  if (profile.method === 'hugo') {
    const names = ['hugo', 'config'].flatMap(base => ['toml', 'yaml', 'yml', 'json'].map(ext => base + '.' + ext));
    check(['', 'config/_default'].some(dir => names.some(name => {
      const file = plain(path.join(root, dir, name));
      return stat(file)?.isFile() && readText(file).trim();
    })), 'implemented Hugo site requires a Hugo configuration file');
  } else check(readText(projectPath(root, 'index.html')).trim(), 'implemented plain-static site requires a nonempty index.html');
  const managed = profile.method === 'hugo' ? 'static/harness/analytics.js' : 'assets/harness/analytics.js';
  if (analytics.enabled || stat(path.join(root, '.harness/analytics-integration.json')) || stat(path.join(root, managed))) {
    const inspection = inspectIntegration(root);
    check(inspection.status === 'current', inspection.errors?.join('; ') || 'analytics integration is not current for the selected method and configuration');
  }
  if (analytics.enabled) siteDocument(root, 'conversion');
  return runtime;
}

export function audit(directory, stage, requested) {
  check(['configured', 'content', 'implemented', 'local', 'candidate'].includes(stage),
    'stage must be configured, content, implemented, local or candidate');
  const root = plain(directory);
  const result = { schemaVersion: 1, status: 'failed', requestedStage: stage, reachedStage: null, candidate: null, checks: [] };
  let id = 'engineering';
  function passed(observation) {
    result.checks.push({ id, status: 'passed', observation });
    if (id !== 'engineering') result.reachedStage = id;
    if (id === stage) result.status = 'passed';
  }
  try {
    const errors = validate(root);
    check(!errors.length, errors.join('; '));
    check(readJson(path.join(root, 'harness.json')).kind === 'project', 'site audit is only available in a downstream project');
    passed('project engineering files are valid');
    id = 'configured';
    const profile = readJson(path.join(root, '.harness/site-profile.json'));
    check(profile.status === 'configured', 'site profile is still draft');
    siteDocument(root, 'brief');
    passed('site choices and a filled Brief are configured');
    if (stage === id) return result;
    id = 'content';
    const structure = siteDocument(root, 'structure', 'content-structure');
    const systems = parseSystemOutputs(structure, profile.pageStructure);
    const families = parsePageFamilies(structure);
    const content = siteDocument(root, 'content');
    const readiness = parseContentReadiness(content);
    const plan = pagePlan(root, structure, profile, families);
    demoRegistry(root, content, readiness);
    passed('Brief, final structure and materialized system outputs are present');
    if (stage === id) return result;
    id = 'implemented';
    const runtime = implementation(root, profile, readJson(path.join(root, '.harness/analytics.json')));
    passed('runtime facts, method anchor and selected analytics integration are present');
    if (stage === id) return result;
    id = stage;
    const local = stage === 'local';
    if (local) Object.assign(result, { releaseEligible: false, localAcceptance: null });
    const publication = local ? null : contentGate(root, content, readiness, 'formal', 'publication');
    const file = reportPath(root, requested, local);
    result[local ? 'localAcceptance' : 'candidate'] = path.relative(root, file).split(path.sep).join('/');
    const note = verifyReport(root, file, local, { profile, runtime, systems, content, readiness, plan, publication });
    passed((local ? 'local report, selected page coverage and bound evidence are complete; not release eligible'
      : 'candidate manifest and required passed evidence are complete') + note);
  } catch (error) {
    result.checks.push({ id, status: 'failed', observation: error.message });
  }
  return result;
}

if (import.meta.main) {
  try {
    const args = options(['project-root', 'stage', 'candidate']);
    const result = audit(args['project-root'] ?? ROOT, args.stage, args.candidate);
    console.log(JSON.stringify(result, null, 2));
    if (result.status !== 'passed') process.exitCode = 1;
  } catch (error) {
    console.error(JSON.stringify({ schemaVersion: 1, status: 'failed', reason: error.message }));
    process.exitCode = 1;
  }
}
