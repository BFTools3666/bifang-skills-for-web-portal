import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, cli, decode, jsonBytes, options, parseJson, plain, readJson, readText, sha256, stat } from './io.mjs';
import { digest, inventory, nonempty, parseRuntime, posixParts, projectPath, sha256Source } from './audit_records.mjs';
import { normalizeProfile } from './site_profile.mjs';
import { origin } from './analytics_config.mjs';
import { exact } from './site_quality.mjs';

const limitation = 'Byte-integrity snapshot only; not acceptance, deployment verification, secret backup or permanent WORM.';
const sections = ['source', 'artifact', 'evidence'];

function identifier(id) {
  check(typeof id === 'string' && id.length <= 64 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id) &&
    !/^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i.test(id), 'ID must be a non-reserved ASCII kebab-case identifier of at most 64 characters');
  return id;
}

function project(directory) {
  const root = plain(directory);
  const meta = readJson(path.join(root, 'harness.json'));
  check(meta?.kind === 'project' && meta.initialized === true, 'snapshot creation requires an initialized downstream project');
  for (let dir = path.dirname(root); ; dir = path.dirname(dir)) {
    check(!stat(path.join(dir, 'harness.json')), 'downstream root must not be nested in another Harness project');
    if (path.dirname(dir) === dir) break;
  }
  return root;
}

function runtimeAt(root) {
  const profile = normalizeProfile(readJson(path.join(root, '.harness/site-profile.json')));
  check(profile.status === 'configured', 'snapshot requires a configured profile and existing runtime');
  return parseRuntime(readText(path.join(root, 'docs/site/runtime.md')), profile.method);
}

function checkEvidence(relative) {
  const parts = posixParts(relative);
  check(parts.length === 2 && parts[0] === 'release' && !['snapshots', 'snapshot-deployments'].includes(parts[1].toLowerCase()),
    'evidence must be one existing release/<id> directory, never snapshots');
}

function rejectSecrets(root, files) {
  for (const relative of Object.keys(files)) {
    const name = path.basename(relative).toLowerCase();
    let secret = /^\.env(?:\.|$)|\.(pem|key|p12|pfx)$|^(id_rsa|id_dsa|id_ecdsa|id_ed25519|credentials(?:\.json)?)$/.test(name);
    if (['.env.example', '.env.sample'].includes(name)) {
      const source = readText(projectPath(root, relative));
      secret = /-----BEGIN .*PRIVATE KEY-----/.test(source) || source.split(/\r?\n/).some(line => {
        const i = line.indexOf('=');
        if (i < 0 || /^\s*#/.test(line)) return false;
        const value = line.slice(i + 1);
        return /secret|token|password|private|credential|api.?key|access.?key/i.test(line.slice(0, i)) &&
          /[^\s'"]/.test(value) && !/replace|your[-_ ]|example|sample|change.?me|todo|\$\{|\{\{/i.test(value);
      });
    }
    check(!secret, 'potential secret file must move to safe external configuration before snapshot: ' + relative);
  }
}

function copyFiles(root, dir, files) {
  fs.mkdirSync(dir);
  for (const [relative, hash] of Object.entries(files)) {
    const source = projectPath(root, relative);
    const content = fs.readFileSync(source);
    check(sha256(content) === hash, 'input changed while copying: ' + source);
    const target = projectPath(dir, relative, false);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, content, { flag: 'wx' });
    fs.chmodSync(target, stat(source).mode & 0o777);
  }
}

function verifyAt(root, id) {
  const file = plain(path.join(root, 'manifest.json'));
  const original = fs.readFileSync(file);
  const manifest = parseJson(decode(original));
  check(exact(manifest, ['schemaVersion', 'kind', 'snapshotId', 'createdAt', 'projectRoot', 'runtime', ...sections, 'limitation']) &&
    manifest.schemaVersion === 1 && manifest.kind === 'website-baseline-snapshot' && manifest.snapshotId === id &&
    manifest.limitation === limitation, 'invalid snapshot manifest');
  check(equal(fs.readdirSync(root).sort(), [...sections, 'manifest.json'].sort()), 'unexpected snapshot entries');
  const runtime = runtimeAt(path.join(root, 'source'));
  check(equal(manifest.runtime, runtime), 'snapshot runtime differs from saved source');
  for (const name of sections) {
    const section = manifest[name];
    check(exact(section, ['originalPath', 'sha256', 'files']), 'invalid snapshot section: ' + name);
    const files = inventory(path.join(root, name));
    check(Object.keys(files).length && equal(section.files, files) && section.sha256 === digest(files), `snapshot ${name} bytes differ from manifest`);
  }
  checkEvidence(manifest.evidence.originalPath);
  check(manifest.source.originalPath === '.' && manifest.artifact.originalPath === runtime.artifactPath, 'invalid snapshot source or artifact origin');
  check(Object.hasOwn(manifest.artifact.files, 'index.html'), 'saved artifact has no root index.html');
  check(sha256Source(path.join(root, 'source'), runtime.artifactPath) === manifest.source.sha256,
    'saved source does not match audit_site source scope');
  for (const name of sections) check(equal(inventory(path.join(root, name)), manifest[name].files), `snapshot ${name} changed during verification`);
  check(fs.readFileSync(plain(file)).equals(original), 'snapshot manifest changed during verification');
  return { manifest, manifestSha256: sha256(original) };
}

// 排他占用最终目录，防止在 Unix 上 rename 覆盖已有空目录。清单作为完成标志最后原子发布。
function publish(temp, target) {
  fs.mkdirSync(plain(target), { mode: 0o700 });
  for (const name of sections) fs.renameSync(path.join(temp, name), path.join(target, name));
  const file = path.join(temp, 'manifest.json');
  fs.linkSync(file, path.join(target, 'manifest.json'));
  fs.unlinkSync(file);
  fs.rmdirSync(temp);
}

export function createSnapshot(directory, snapshotId, evidence) {
  identifier(snapshotId);
  const root = project(directory), runtime = runtimeAt(root);
  checkEvidence(evidence);
  const originals = { source: '.', artifact: runtime.artifactPath, evidence };
  const live = name => path.join(root, originals[name]);
  const list = name => inventory(live(name), name === 'source' ? runtime.artifactPath : null);
  const manifest = { schemaVersion: 1, kind: 'website-baseline-snapshot', snapshotId,
    createdAt: new Date().toISOString(), projectRoot: root, runtime, limitation };
  for (const name of sections) {
    const files = list(name);
    check(Object.keys(files).length, 'snapshot inventory must contain at least one file: ' + live(name));
    rejectSecrets(live(name), files);
    manifest[name] = { originalPath: originals[name], sha256: digest(files), files };
  }
  check(Object.hasOwn(manifest.artifact.files, 'index.html'), 'artifact requires an existing root index.html');
  const parent = plain(path.join(root, 'release/snapshots'));
  fs.mkdirSync(parent, { recursive: true });
  const target = plain(path.join(parent, snapshotId));
  check(!stat(target), 'snapshot already exists: ' + target);
  const temp = fs.mkdtempSync(path.join(parent, '.' + snapshotId + '-'));
  try {
    for (const name of sections) copyFiles(live(name), path.join(temp, name), manifest[name].files);
    fs.writeFileSync(path.join(temp, 'manifest.json'), jsonBytes(manifest), { flag: 'wx' });
    const { manifestSha256 } = verifyAt(temp, snapshotId);
    for (const name of sections) check(equal(list(name), manifest[name].files), name + ' changed during snapshot creation');
    check(sha256Source(root, runtime.artifactPath) === manifest.source.sha256, 'source changed during snapshot creation');
    publish(temp, target);
    return { status: 'snapshot-created', snapshot: target, manifestSha256, limitation };
  } catch (error) {
    throw new Error(`${error.message}; inspect incomplete snapshot at ${temp} and ${target}`);
  }
}

export function verifySnapshot(directory) {
  const snapshot = plain(directory), snapshotId = identifier(path.basename(snapshot));
  const { manifestSha256 } = verifyAt(snapshot, snapshotId);
  return { status: 'snapshot-verified', snapshot, snapshotId, manifestSha256, limitation };
}

export function recordDeployment(directory, snapshotId, recordId, deploymentId, productionOrigin) {
  const root = project(directory);
  identifier(snapshotId);
  identifier(recordId);
  productionOrigin = origin(productionOrigin);
  check(nonempty(deploymentId), 'an observed deployment ID is required');
  const { manifest, manifestSha256 } = verifyAt(path.join(root, 'release/snapshots', snapshotId), snapshotId);
  check(manifest.runtime.productionOrigin === productionOrigin, 'deployment origin must equal the saved runtime productionOrigin');
  const dir = plain(path.join(root, 'release/snapshot-deployments'));
  fs.mkdirSync(dir, { recursive: true });
  const record = plain(path.join(dir, recordId + '.json'));
  const deploymentVerification = 'not-performed-by-this-tool';
  fs.writeFileSync(record, jsonBytes({ schemaVersion: 1, recordId, snapshotId, snapshotManifestSha256: manifestSha256,
    deploymentId: deploymentId.trim(), productionOrigin, recordedAt: new Date().toISOString(), deploymentVerification }), { flag: 'wx' });
  return { status: 'deployment-association-recorded', record, deploymentVerification };
}

if (import.meta.main) cli(() => {
  const [action, ...args] = process.argv.slice(2);
  const fields = { create: ['project-root', 'snapshot-id', 'evidence'], verify: ['snapshot'],
    'record-deployment': ['project-root', 'snapshot-id', 'record-id', 'deployment-id', 'production-origin'] };
  if (action === '--help' || action === '-h') return 'node scripts/snapshot_site.mjs <create|verify|record-deployment> --help';
  check(Object.hasOwn(fields, action), 'choose create, verify or record-deployment');
  const opts = options(fields[action], [], [], args);
  for (const key of fields[action]) check(key === 'project-root' || opts[key], 'required: --' + key);
  const root = opts['project-root'] ?? ROOT;
  if (action === 'create') return createSnapshot(root, opts['snapshot-id'], opts.evidence);
  if (action === 'verify') return verifySnapshot(opts.snapshot);
  return recordDeployment(root, opts['snapshot-id'], opts['record-id'], opts['deployment-id'], opts['production-origin']);
});
