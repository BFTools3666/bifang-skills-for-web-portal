import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import { once } from 'node:events';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { ROOT } from '../scripts/io.mjs';
import { previewServer, portNumber } from '../scripts/serve.mjs';
import { run, scratch, site, symlink, write } from './helpers.mjs';

async function serve(t, dir, examples = false) {
  const server = previewServer(dir, examples).listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => server.close());
  return server.address().port;
}
function request(port, pathname, method = 'GET') {
  return new Promise((resolve, reject) => {
    http.get({ host: '127.0.0.1', port, path: pathname, method }, response => {
      let body = '';
      response.setEncoding('utf8');
      response.on('data', data => { body += data; });
      response.on('end', () => resolve({ code: response.statusCode, headers: response.headers, body }));
    }).on('error', reject);
  });
}
test('示例服务器不公开项目配置和源码', async t => {
  const port = await serve(t, ROOT, true);
  for (const file of ['/examples/components/', '/examples/layouts/', '/assets/website-base/interactions.js']) {
    assert.equal((await request(port, file)).code, 200);
  }
  for (const file of ['/scripts/io.mjs', '/harness.json', '/.harness/analytics.json']) assert.equal((await request(port, file)).code, 404);
});

test('本地预览首页、子目录、媒体类型、HEAD 和路径边界', async t => {
  const root = scratch(t), dir = path.join(root, 'dist');
  write(dir, 'index.html', '主页');
  write(dir, 'about/index.html', '介绍');
  write(dir, 'app.css', 'body{}');
  write(dir, 'assets/a.mjs', 'export {}');
  const outside = write(root, 'secret', 'secret');
  const port = await serve(t, dir);
  assert.equal((await request(port, '/?x=1')).body, '主页');
  assert.equal((await request(port, '/about')).code, 301);
  assert.equal((await request(port, '/about/')).body, '介绍');
  assert.match((await request(port, '/app.css')).headers['content-type'], /text\/css/);
  const head = await request(port, '/assets/a.mjs', 'HEAD');
  assert.match(head.headers['content-type'], /javascript/);
  assert.equal(head.body, '');
  assert.equal((await request(port, '/', 'POST')).code, 405);
  for (const name of ['/assets/', '/../secret', '/%2e%2e%2fsecret', '/%5csecret', '/%00', '/%xx']) {
    assert.ok((await request(port, name)).code >= 400, name);
  }
  if (symlink(t, outside, path.join(dir, 'after'))) assert.equal((await request(port, '/after')).code, 403);
});

test('非法端口、草稿、未构建和包含链接的目录不启动服务', t => {
  for (const value of ['0', '65536', '12x', '-10', '']) assert.throws(() => portNumber(value));
  for (const choices of [null, {}]) {
    const root = site(t, choices);
    fs.copyFileSync(path.join(ROOT, 'templates/bifang/preview.mjs'), path.join(root, 'scripts/preview.mjs'));
    assert.match(run(root, 'preview', [], 1), /请先/);
    write(root, 'dist/index.html', 'home');
    if (!choices) assert.match(run(root, 'preview', [], 1), /请先/);
    else if (symlink(t, path.join(root, 'harness.json'), path.join(root, 'dist/link'))) assert.match(run(root, 'preview', [], 1), /链接/);
  }
});

for (const [method, output] of [['hugo', 'public'], ['plain-static', 'dist']]) {
  test('无外部命令可用时启动 ' + method + ' 预览', { timeout: 10000 }, async t => {
    const root = site(t, { method });
    const file = path.join(root, 'scripts/preview.mjs');
    fs.copyFileSync(path.join(ROOT, 'templates/bifang/preview.mjs'), file);
    write(root, output + '/index.html', method);
    const probe = http.createServer().listen(0, '127.0.0.1');
    await once(probe, 'listening');
    const port = probe.address().port;
    await new Promise(resolve => probe.close(resolve));
    const child = spawn(process.execPath, [file, String(port)], { env: { ...process.env, PATH: '' } });
    t.after(async () => { if (child.kill()) await once(child, 'exit'); });
    const [data] = await once(child.stdout, 'data');
    assert.ok(data.toString().includes('127.0.0.1:' + port));
    assert.equal((await request(port, '/')).body, method);
    assert.equal((await request(port, '/harness.json')).code, 404);
  });
}
