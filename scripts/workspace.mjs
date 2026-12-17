import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const pack = fileURLToPath(new URL('../', import.meta.url));
const form = JSON.parse(fs.readFileSync(path.join(pack, '.agents/skills/website-initialize/references/creation-form.json')));
const read = (root, file) => JSON.parse(fs.readFileSync(path.join(root, 'site', file), 'utf8'));

// 仅运行当前能力包的工具。扫描、预览或核验陌生项目时不执行站点里的脚本。
function runTool(name, args) {
  const python = process.platform === 'win32' ? 'python' : 'python3';
  const result = spawnSync(python, ['-X', 'utf8', '-B', path.join(pack, 'scripts', name), ...args],
    { encoding: 'utf8', windowsHide: true });
  if (result.error) throw new Error('门户网站需要 Python 3.10+，无法运行 ' + python + '：' + result.error.message);
  if (result.status !== 0) throw new Error(name + ' 执行失败：' + (result.stderr || result.stdout).trim());
  return result.stdout;
}

export function validateOptions({ options, identity }) {
  if (identity.targetPlatforms.length !== 1 || identity.targetPlatforms[0] !== 'web') {
    throw new Error('门户网站的目标平台应为 web');
  }
  for (const [id, value] of Object.entries(options)) {
    const field = form.fields.find(item => item.id === id);
    if (!field?.options.some(option => option.value === value)) {
      throw new Error('无效的门户网站选项：web-portal.' + id);
    }
  }
}

export function initialize({ root, identity, options, identityResources }) {
  const site = path.join(root, 'site');
  const slug = identity.projectId.replaceAll('_', '-');
  // 复用原初始化器和来源锁；未选择的技术、语言、栏目保留在草稿中。
  const scratch = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'bifang-portal-'));
  const profile = path.join(scratch, 'draft.json');
  let result;
  try {
    fs.writeFileSync(profile, JSON.stringify({ schemaVersion: 3, status: 'draft', ...options }));
    result = JSON.parse(runTool('initialize_site.py', ['--target', site, '--name=' + identity.nameZh,
      '--slug', slug, '--profile', profile, '--bifang-member', '--apply']));
  } finally {
    fs.rmSync(profile, { force: true });
    fs.rmdirSync(scratch);
  }
  fs.writeFileSync(path.join(site, 'assets/logo.png'), identityResources.logo, { flag: 'wx' });
  const manifest = { name: slug, private: true, version: '0.1.0',
    scripts: { dev: 'node scripts/preview.mjs', test: 'node --test --test-reporter=tap scripts/portal.test.mjs' } };
  fs.writeFileSync(path.join(site, 'package.json'), JSON.stringify(manifest, null, 2) + '\n', { flag: 'wx' });
  for (const file of ['preview.mjs', 'portal.test.mjs']) {
    fs.copyFileSync(path.join(pack, 'templates/bifang', file), path.join(site, 'scripts', file), fs.constants.COPYFILE_EXCL);
  }
  return { member: 'site', siteProfile: result.siteProfile, websiteRuntime: result.websiteRuntime };
}

export function detect({ directory, files }) {
  if (directory !== 'site') return null;
  const metadata = files.readJson('site/harness.json');
  if (metadata?.kind !== 'project' || metadata.bifangMember !== true ||
      !files.mark('site/WEBSITE.md') || !files.mark('site/.harness/site-profile.json')) return null;
  return { selection: ['web-portal.adapter'], targets: ['web'] };
}

export function check({ root }) {
  const site = path.join(root, 'site');
  runTool('validate_harness.py', ['--root', site]);
  const metadata = read(root, 'harness.json');
  if (metadata.kind !== 'project' || metadata.bifangMember !== true) throw new Error('需要已初始化的毕方门户站点');
  for (const file of ['assets/logo.png', 'scripts/preview.mjs', 'scripts/portal.test.mjs', 'package.json']) {
    if (!fs.lstatSync(path.join(site, file), { throwIfNoEntry: false })?.isFile()) throw new Error('门户网站缺少 ' + file);
  }
  const { status, method, siteType } = read(root, '.harness/site-profile.json');
  return { member: 'site', status, method, siteType, ready: { package: false },
    workspace: { technologies: ['门户网站', ...(method ? [method === 'hugo' ? 'Hugo' : 'HTML/CSS/JS'] : [])],
      development: [{ id: 'portal', cwd: 'site', command: 'node', args: ['scripts/preview.mjs'], forwardArgs: true }] },
    unit: { cwd: 'site', command: 'node', args: ['--test', '--test-reporter=tap', 'scripts/portal.test.mjs'], reporter: 'tap' } };
}

export function version({ root }) {
  return read(root, 'package.json').version;
}

export function renderVersion({ editJsonVersion }) {
  editJsonVersion('site/package.json');
}
