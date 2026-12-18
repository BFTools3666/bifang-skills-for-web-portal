import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, decode, jsonBytes, options, parseJson, plain, readJson, stat } from './io.mjs';
import { digest, inventory, parseRuntime } from './audit_records.mjs';
import { validate } from './validate_harness.mjs';

function artifactState(file) {
  if (!stat(plain(file))) return { exists: false, files: 0, sha256: null };
  check(stat(file).isDirectory(), 'artifact path must be a directory');
  const entries = inventory(file);
  const files = Object.keys(entries).length;
  return { exists: true, files, sha256: files ? digest(entries) : null };
}

// 只准备空目录。保留上次产物，即使创建新目录失败也不删除备份。
export function prepare(directory, buildId, apply = false) {
  check(typeof buildId === 'string' && /^[a-z0-9][a-z0-9-]{0,63}$/.test(buildId), 'build-id must be 1..64 lowercase ASCII letters, digits or hyphens');
  const root = plain(directory);
  const errors = validate(root);
  check(!errors.length, errors.join('; '));
  check(readJson(path.join(root, 'harness.json')).kind === 'project', 'build preparation requires a downstream project');
  const inputs = ['.harness/site-profile.json', 'docs/site/runtime.md'].map(name => path.join(root, name));
  const original = inputs.map(file => fs.readFileSync(plain(file)));
  const profile = parseJson(decode(original[0]));
  check(profile.status === 'configured', 'build preparation requires a configured profile');
  const { artifactPath: name } = parseRuntime(decode(original[1]), profile.method);
  const artifactPath = path.join(root, name);
  const archive = plain(path.join(root, 'release/build-backups', buildId));
  check(!stat(archive), 'build-id already exists; use a new build-id: ' + archive);
  const previousArtifact = artifactState(artifactPath);
  const saved = path.join(archive, name);
  const result = { status: 'preview', buildId, artifactPath, backupPath: previousArtifact.exists ? saved : null,
    previousArtifact, buildExecuted: false,
    note: 'Stop any process writing the output first. This is not a build or production baseline.' };
  if (!apply) return result;
  check(inputs.every((file, i) => fs.readFileSync(plain(file)).equals(original[i])) && equal(artifactState(artifactPath), previousArtifact),
    'build inputs or artifact changed during preparation');
  fs.mkdirSync(plain(path.dirname(archive)), { recursive: true });
  fs.mkdirSync(plain(archive));
  if (previousArtifact.exists) {
    fs.renameSync(plain(artifactPath), saved);
    check(equal(artifactState(saved), previousArtifact), `artifact changed while moving; retained at ${saved}; do not build`);
  }
  try { fs.mkdirSync(artifactPath); }
  catch (error) { throw new Error(`cannot create empty artifact directory; backup retained at ${saved}: ${error.message}`); }
  result.status = 'prepared';
  fs.writeFileSync(path.join(archive, 'preparation.json'), jsonBytes(result), { flag: 'wx' });
  return result;
}

if (import.meta.main) {
  try {
    const args = options(['root', 'build-id'], ['apply']);
    console.log(JSON.stringify(prepare(args.root ?? ROOT, args['build-id'], args.apply), null, 2));
  } catch (error) {
    console.error(JSON.stringify({ status: 'failed', error: error.message }));
    process.exitCode = 1;
  }
}
