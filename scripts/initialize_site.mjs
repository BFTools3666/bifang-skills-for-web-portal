import fs from 'node:fs';
import path from 'node:path';
import { ROOT, check, cli, inside, jsonBytes, options, plain, readJson, readText, sha256, stat } from './io.mjs';
import { COMMON_FILES, SOURCE_ONLY_FILES } from './harness_files.mjs';
import { validate } from './validate_harness.mjs';
import { initialAnalytics } from './analytics_config.mjs';
import { initialProfile, normalizeProfile } from './site_profile.mjs';

export function questionnaire(source = ROOT) {
  const doc = readText(path.join(source, 'templates/initialization-form.md')).replaceAll('\r\n', '\n');
  const parts = doc.split('<!-- harness-initialization-questionnaire:v1 -->');
  const block = /^\s*\x60{3}text\n(.*?)\n\x60{3}/s.exec(parts[1] ?? '')?.[1].trim();
  check(parts.length === 2 && block, 'initialization form must contain one nonempty questionnaire block');
  return block;
}

function checkTarget(source, target) {
  check(path.isAbsolute(target), 'target must be an absolute path');
  target = plain(target);
  check(!stat(target) || stat(target).isDirectory(), 'target must be a directory, not an existing file');
  check(!inside(source, target) && !inside(target, source), 'target must be outside and must not contain the source Harness');
  let parent = path.dirname(target);
  check(stat(parent)?.isDirectory(), 'target parent must already exist');
  for (;;) {
    check(!stat(path.join(parent, 'harness.json')), 'target must be outside another Harness project');
    if (path.dirname(parent) === parent) return target;
    parent = path.dirname(parent);
  }
}

// 不读取已有业务文件的内容。确认允许在非空目录添加文件也不授权覆盖。
function inspect(target, files, allowNonempty) {
  const existingEntries = stat(target) ? fs.readdirSync(target).sort() : [];
  const targetState = existingEntries.length ? 'nonempty' : stat(target) ? 'empty' : 'new';
  const conflicts = new Set();
  for (const relative of Object.keys(files)) {
    const file = plain(path.join(target, relative));
    for (let p = file; p !== target; p = path.dirname(p)) {
      const info = stat(p);
      if (info && (p === file || !info.isDirectory())) conflicts.add(path.relative(target, p).split(path.sep).join('/'));
    }
  }
  for (const file of SOURCE_ONLY_FILES) if (stat(path.join(target, file))) conflicts.add(file);
  const requiresConfirmation = targetState === 'nonempty' && !allowNonempty;
  return { targetState, existingEntries, requiresConfirmation, conflicts: [...conflicts].sort(),
    canApply: !requiresConfirmation && !conflicts.size };
}

function writable({ requiresConfirmation, conflicts }) {
  check(!requiresConfirmation, 'nonempty target requires explicit user confirmation; use --allow-nonempty only after confirmation');
  check(!conflicts.length, 'target has conflicting paths; no files written and no overwrite allowed: ' + conflicts.join(', '));
}

export function planFiles(source, name, slug, profile = initialProfile(), bifangMember = false) {
  check(name.trim() && [...name].length <= 120 && !/[\x00-\x1f]/.test(name),
    'name must be a nonempty single line of at most 120 characters');
  check(/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug) && slug.length <= 64,
    'slug must use ASCII kebab-case and be at most 64 characters');
  profile = normalizeProfile(profile);
  check(profile.status === 'draft', 'initialization accepts draft choices only; configure the website in its own project');
  const errors = validate(source);
  check(!errors.length, 'invalid source Harness: ' + errors.join('; '));
  const meta = readJson(path.join(source, 'harness.json'));
  check(meta.kind === 'harness', 'terminal website projects cannot initialize another project');
  const routing = bifangMember ? 'WEBSITE.md' : 'AGENTS.md';
  const files = {}, entries = {};
  const sources = Object.fromEntries(COMMON_FILES.map(file => [file, file]));
  sources[routing] = 'templates/project-agents.txt';
  sources['README.md'] = 'templates/project-readme.txt';
  for (const [relative, sourcePath] of Object.entries(sources)) {
    const original = fs.readFileSync(plain(path.join(source, sourcePath)));
    let data = original;
    if (relative !== sourcePath) {
      const escaped = name.trim().replace(/[\\\x60*_{}\[\]()#+.!<>|]/g, '\\$&');
      data = Buffer.from(original.toString('utf8').replaceAll('{{ROUTING}}', routing)
        .replaceAll('{{OPEN_PROJECT}}', bifangMember ? '在毕方门户成员的 site/ 目录中，' : '把本目录拖入 Codex，作为独立项目打开，')
        .replaceAll('{{PROJECT_POLICY}}', bifangMember ? 'Git 由外层 Harness 管理。网站版本来源为本站 package.json。' : '不管理 Git。')
        .replaceAll('{{NAME}}', () => escaped));
    }
    files[relative] = data;
    entries[relative] = { sourcePath, sourceSha256: sha256(original), installedSha256: sha256(data) };
  }
  files['harness.json'] = jsonBytes({ schemaVersion: 1, kind: 'project', name: name.trim(), slug,
    initialized: true, ...(bifangMember && { bifangMember }) });
  files['.harness/site-profile.json'] = jsonBytes(profile);
  files['.harness/analytics.json'] = jsonBytes(initialAnalytics());
  files['.harness/upstream-lock.json'] = jsonBytes({ schemaVersion: 1, sourceName: meta.name, sourceVersion: meta.version,
    createdAt: new Date().toISOString(), files: entries });
  return files;
}

export function initialize({ source = ROOT, target, name, slug, apply = false, profile, allowNonempty, bifangMember }) {
  source = plain(source);
  target = checkTarget(source, target);
  const files = planFiles(source, name, slug, profile, bifangMember);
  const inspection = inspect(checkTarget(source, target), files, allowNonempty);
  if (apply) {
    writable(inspection);
    if (!stat(target)) fs.mkdirSync(target);
    // 预览之后目录可能已经改变，创建前再次检查，并逐文件排他写入。
    writable(inspect(checkTarget(source, target), files, allowNonempty));
    try {
      for (const [relative, data] of Object.entries(files)) {
        const file = plain(path.join(target, relative));
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(plain(file), data, { flag: 'wx' });
      }
      const errors = validate(target);
      check(!errors.length, errors.join('; '));
    } catch (error) {
      throw new Error(`initialization incomplete at ${target}; no automatic deletion: ${error.message}`);
    }
  }
  return { status: apply ? 'created' : 'preview', target, fileCount: Object.keys(files).length, files: Object.keys(files).sort(),
    websiteRuntime: 'not-created', ...inspection, siteProfile: JSON.parse(files['.harness/site-profile.json']),
    analyticsConfig: JSON.parse(files['.harness/analytics.json']) };
}

if (import.meta.main) cli(() => {
  const args = options(['target', 'name', 'slug', 'profile'], ['apply', 'bifang-member', 'allow-nonempty', 'questionnaire']);
  if (args.questionnaire || !Object.keys(args).length) {
    check(Object.keys(args).length <= 1, '--questionnaire cannot be combined with creation arguments');
    return questionnaire();
  }
  const missing = ['target', 'name', 'slug'].filter(k => args[k] === undefined).map(k => '--' + k);
  check(!missing.length, 'creation requires ' + missing.join(', ') + '; use --questionnaire to ask first');
  return initialize({ ...args, profile: args.profile ? readJson(args.profile) : undefined,
    bifangMember: args['bifang-member'], allowNonempty: args['allow-nonempty'] });
}, console.error);
