import fs from 'node:fs';
import path from 'node:path';
import { ROOT, plain, readJson, stat } from './io.mjs';
import { portNumber, serve } from './serve.mjs';

const profile = readJson(path.join(ROOT, '.harness/site-profile.json'));
const output = plain(path.join(ROOT, profile.method === 'hugo' ? 'public' : 'dist'));
const port = portNumber(process.argv[2] ?? '1313');
if (profile.status !== 'configured' || !['hugo', 'plain-static'].includes(profile.method) ||
    !stat(output)?.isDirectory() || !stat(path.join(output, 'index.html'))?.isFile()) {
  throw new Error('请先按 site/WEBSITE.md 完成配置和页面实现，再按 docs/site/runtime.md 构建预览产物。');
}
if (fs.readdirSync(output, { recursive: true, withFileTypes: true }).some(entry => entry.isSymbolicLink())) {
  throw new Error('预览目录不能含链接');
}
serve(output, port);
