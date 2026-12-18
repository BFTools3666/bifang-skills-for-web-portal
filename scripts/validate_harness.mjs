// 工程自检只读取文件，不导入被检查项目里的脚本。
import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, inside, object, options, parseJson, plain, readJson, readText, stat } from './io.mjs';
import { COMMON_FILES, SKILLS, SOURCE_ONLY_FILES, requiredFiles } from './harness_files.mjs';
import { normalizeAnalytics } from './analytics_config.mjs';
import { normalizeProfile } from './site_profile.mjs';
import { catalog } from './site_quality.mjs';

const version = /^\d+\.\d+\.\d+$/;
const facts = {
  '.harness/site-profile.json': [normalizeProfile, 'site profile'],
  '.harness/analytics.json': [normalizeAnalytics, 'analytics configuration'],
};

function checkLock(lock, routing) {
  check(object(lock) && lock.schemaVersion === 1, 'invalid upstream lock schema');
  const expected = new Set([...COMMON_FILES, routing, 'README.md']);
  check(object(lock.files) && equal(new Set(Object.keys(lock.files)), expected),
    'upstream lock inventory differs from managed files');
  check(version.test(lock.sourceVersion), 'invalid sourceVersion in upstream lock');
  for (const [file, entry] of Object.entries(lock.files)) {
    check(object(entry), 'invalid lock entry: ' + file);
    const source = file === routing ? 'templates/project-agents.txt' : file === 'README.md' ? 'templates/project-readme.txt' : file;
    check(entry.sourcePath === source, 'unexpected sourcePath in lock: ' + file);
    for (const key of ['sourceSha256', 'installedSha256']) {
      check(/^[a-f0-9]{64}$/.test(entry[key]), `invalid ${key}: ${file}`);
    }
  }
}

function checkSkills(root, kind, routing, texts, errors) {
  const expected = kind === 'harness' ? SKILLS : SKILLS.slice(1);
  const folder = plain(path.join(root, '.agents/skills'));
  const actual = fs.readdirSync(folder, { withFileTypes: true })
    .filter(d => d.isDirectory() && stat(path.join(folder, d.name, 'SKILL.md'))).map(d => d.name);
  const missing = expected.filter(k => !actual.includes(k));
  const extra = kind === 'harness' ? actual.filter(k => !expected.includes(k)) : [];
  if (missing.length || extra.length) errors.push(`skills mismatch: missing=${missing}, extra=${extra}`);
  for (const name of expected) {
    const file = `.agents/skills/${name}/SKILL.md`;
    const header = /^---\r?\n(.*?)\r?\n---(?:\r?\n|$)/s.exec(texts[file] ?? '');
    if (!header) { errors.push(name + ': missing frontmatter'); continue; }
    const fields = Object.fromEntries([...header[1].matchAll(/^(name|description):[ \t]*([^\r\n]+)$/gm)].map(m => m.slice(1)));
    if (fields.name !== name || !fields.description?.trim()) errors.push(name + ': invalid name or description');
    if (!texts[routing]?.includes(file)) errors.push(name + ': absent from ' + routing + ' routing');
  }
}

export function validate(directory = ROOT, replaceable = null) {
  if (replaceable !== null && !Object.hasOwn(facts, replaceable)) return ['unsupported replaceable project fact'];
  const errors = [], texts = {};
  const root = path.resolve(directory);
  let kind, routing;
  try {
    const meta = readJson(path.join(root, 'harness.json'));
    check(object(meta), 'harness.json must be an object');
    kind = meta.kind;
    check(meta.schemaVersion === 1 && ['harness', 'project'].includes(kind), 'unsupported schemaVersion or kind');
    check(typeof meta.name === 'string' && meta.name.trim(), 'name must be a nonempty string');
    check(meta.initialized === (kind === 'project'), 'initialized does not match kind');
    check(kind !== 'harness' || version.test(meta.version), 'source version must use three numeric components');
    routing = kind === 'project' && meta.bifangMember === true ? 'WEBSITE.md' : 'AGENTS.md';
  } catch (error) { return [error.message]; }

  for (const file of requiredFiles(kind, routing)) {
    try {
      const target = plain(path.join(root, file));
      if (file === replaceable) continue;
      check(stat(target)?.isFile(), 'missing regular file');
      const content = readText(target);
      check(!content.includes('\0'), 'NUL in text');
      texts[file] = content;
      if (file.endsWith('.json')) parseJson(content);
    } catch (error) { errors.push(file + ': ' + error.message); }
  }
  try { catalog(root); } catch (error) { errors.push('block quality catalog: ' + error.message); }
  try { checkSkills(root, kind, routing, texts, errors); } catch (error) { errors.push(error.message); }
  for (const [file, content] of Object.entries(texts)) {
    if (!file.endsWith('.md')) continue;
    const doc = content.replace(/\x60{3}.*?\x60{3}/gs, '');
    for (const [, link] of doc.matchAll(/\[[^\]\n]+\]\(([^)\n]+)\)/g)) {
      const target = link.split(/[?#]/)[0];
      if (!target || /^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(target)) continue;
      try {
        const resolved = path.resolve(root, path.dirname(file), decodeURIComponent(target));
        if (inside(root, resolved) && inside(root, fs.realpathSync(resolved))) continue;
      } catch { /* 解码失败、越界和缺失统一作为断链报告。 */ }
      errors.push(`${file}: broken or escaping local link: ${link}`);
    }
  }
  if (kind === 'project') {
    for (const [file, [normalize, label]] of Object.entries(facts)) {
      if (file === replaceable) continue;
      try {
        const value = parseJson(texts[file] ?? '{}');
        check(equal(value, normalize(value)), label + ' must store the complete normalized configuration');
      } catch (error) { errors.push(file + ': ' + error.message); }
    }
    for (const file of SOURCE_ONLY_FILES) {
      if (stat(path.join(root, file))) errors.push('project retained source-only file: ' + file);
    }
    try { checkLock(parseJson(texts['.harness/upstream-lock.json'] ?? '{}'), routing); }
    catch (error) { errors.push(error.message); }
  }
  return errors;
}

if (import.meta.main) {
  const errors = validate(options(['root']).root);
  for (const error of errors) console.error('ERROR: ' + error);
  if (errors.length) process.exitCode = 1;
  else console.log('Harness files validated; website behavior and deployment were not tested.');
}
