import fs from 'node:fs';
import path from 'node:path';
import { ROOT, check, cli, jsonBytes, options, plain, readJson, stat } from './io.mjs';

const collectionsAvailable = ['articles', 'help-center', 'changelog'];

function seedLanguage(language) {
  if (/^zh-(cn|hans|hans-cn)$/i.test(language)) return 'zh-CN';
  if (/^en(-|$)/i.test(language)) return 'en';
  throw new Error(`no bundled translation for ${language}; translate the short seed set explicitly`);
}

export function prepare(root, collections, languages, apply = false) {
  check(readJson(path.join(root, 'harness.json')).kind === 'project',
    'Demo content is prepared only in an independent website project');
  const profile = readJson(path.join(root, '.harness/site-profile.json'));
  check(profile.status === 'configured', 'configure site choices before preparing Demo content');
  check(collections?.length && new Set(collections).size === collections.length &&
    collections.every(k => collectionsAvailable.includes(k)), 'choose distinct supported collections');
  const enabled = profile.languages;
  languages ??= enabled;
  check(Array.isArray(enabled) && Array.isArray(languages) && languages.length && [...enabled, ...languages].every(
    v => typeof v === 'string' && /^[a-z]{2,8}(?:-[a-z0-9]{1,8})*$/i.test(v)), 'configured language codes must be safe locale identifiers');
  check(new Set(languages).size === languages.length && languages.every(v => enabled.includes(v)),
    'languages must be a nonempty distinct subset of configured languages');
  const files = {}, assets = path.join(root, 'assets/demo');
  for (const language of languages) {
    const seed = seedLanguage(language);
    const data = readJson(path.join(assets, `content.${seed}.json`));
    check(data.schemaVersion === 1 && data.language === seed, 'invalid bundled content metadata');
    for (const name of collections) {
      check(data.collections[name], 'missing bundled collection: ' + name);
      files[`${name}.${language}.json`] = jsonBytes({ language, ...data.collections[name] });
    }
  }
  if (collections.includes('articles')) files['shared-cover.svg'] = fs.readFileSync(plain(path.join(assets, 'shared-cover.svg')));
  const output = plain(path.join(root, '.harness/demo-content'));
  check(!stat(output) || stat(output).isDirectory(), 'Demo output must be a directory');
  // 整批预检后再写入，用户已经改过的文件不能被新素材覆盖。
  const reused = [];
  for (const [name, data] of Object.entries(files)) {
    const file = plain(path.join(output, name));
    if (!stat(file)) continue;
    check(stat(file).isFile() && fs.readFileSync(file).equals(data), 'existing Demo file differs; preserve and adapt it manually: ' + name);
    reused.push(name);
  }
  if (apply) {
    fs.mkdirSync(output, { recursive: true });
    for (const [name, data] of Object.entries(files)) {
      if (!reused.includes(name)) fs.writeFileSync(plain(path.join(output, name)), data, { flag: 'wx' });
    }
  }
  return { status: apply ? 'prepared' : 'preview', output, files: Object.keys(files).sort(),
    reused: reused.sort(), languages, collections, websitePagesCreated: false };
}

if (import.meta.main) cli(() => {
  const argv = [];
  let group;
  for (const arg of process.argv.slice(2)) {
    if (arg.startsWith('--')) group = ['--collections', '--languages'].includes(arg) ? arg : undefined;
    else if (group && argv.at(-1) !== group) argv.push(group);
    argv.push(arg);
  }
  const args = options(['root'], ['apply'], ['collections', 'languages'], argv);
  return prepare(args.root ?? ROOT, args.collections, args.languages, args.apply);
}, console.error);
