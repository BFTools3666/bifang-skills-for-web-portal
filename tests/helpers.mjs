import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { ROOT, jsonBytes, readJson } from '../scripts/io.mjs';
import { initialize } from '../scripts/initialize_site.mjs';
import { configure } from '../scripts/configure_site.mjs';

export function scratch(t) {
  const root = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), 'web-portal-test-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  return root;
}

export function write(root, relative, value) {
  const file = path.join(root, relative);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, typeof value === 'string' || Buffer.isBuffer(value) ? value : jsonBytes(value));
  return file;
}

export const read = (root, relative) => fs.readFileSync(path.join(root, relative), 'utf8');
export const json = (root, relative) => readJson(path.join(root, relative));
export const args = target => ({ target, name: '示例站点', slug: 'web-example' });
export const profile = { schemaVersion: 3, status: 'configured', method: 'plain-static', defaultLanguage: 'en', multilingual: false };
export const analytics = { schemaVersion: 1, enabled: true, loadPolicy: 'after-consent', environments: ['production'],
  productionOrigins: ['https://www.acme.cn'], providers: [{ type: 'google-analytics', measurementId: 'G-ABC123' }],
  events: [{ name: 'page_view', parameters: ['page_path'] }] };
export function site(t, choices = {}) {
  const root = path.join(scratch(t), 'site');
  initialize({ ...args(root), apply: true });
  if (choices) configure(root, { ...profile, ...choices }, true);
  return root;
}

// 使用绝对路径和空 PATH，验证复制到站点的命令只需要当前 Node 运行时。
export function run(root, script, args = [], status = 0) {
  const file = path.join(root, 'scripts', script + '.mjs');
  const result = spawnSync(process.execPath, [file, ...args], { cwd: ROOT, encoding: 'utf8', env: { ...process.env, PATH: '' } });
  assert.equal(result.status, status, result.error?.message || result.stdout + result.stderr);
  return (result.stdout || result.stderr).trim();
}

export function symlink(t, source, target, type = 'file') {
  try { fs.symlinkSync(source, target, type); return true; }
  catch (error) {
    if (error.code !== 'EPERM') throw error;
    t.skip('当前系统未授权创建符号链接');
    return false;
  }
}
