import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

process.chdir(path.dirname(import.meta.dirname));
const profile = JSON.parse(fs.readFileSync('.harness/site-profile.json', 'utf8'));
const output = profile.method === 'hugo' ? 'public' : 'dist';
const port = process.argv[2] ?? '1313';
if (!/^\d+$/u.test(port) || Number(port) < 1 || Number(port) > 65535) throw new Error('请提供有效的预览端口');
if (profile.status !== 'configured' || !fs.lstatSync(output, { throwIfNoEntry: false })?.isDirectory() ||
    !fs.lstatSync(output + '/index.html', { throwIfNoEntry: false })?.isFile()) {
  throw new Error('请先按 site/WEBSITE.md 完成配置和页面实现，再按 docs/site/runtime.md 构建预览产物。');
}
// 只在回环地址提供已构建目录，拒绝将链接指向的项目文件带入预览。
if (fs.readdirSync(output, { recursive: true, withFileTypes: true }).some(entry => entry.isSymbolicLink())) {
  throw new Error('预览目录不能含链接');
}
console.log('预览 ' + output + ' http://127.0.0.1:' + port);
const result = spawnSync(process.platform === 'win32' ? 'python' : 'python3',
  ['-B', '-m', 'http.server', port, '--bind', '127.0.0.1', '--directory', output], { stdio: 'inherit', windowsHide: true });
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
