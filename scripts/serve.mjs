// 预览只绑定回环地址，关闭目录枚举。每次请求重新检查路径，拒绝启动后出现的链接。
import fs from 'node:fs';
import path from 'node:path';
import { createServer } from 'node:http';
import { ROOT, check, inside, plain, stat } from './io.mjs';

const types = {
  html: 'text/html', htm: 'text/html', css: 'text/css', js: 'text/javascript', mjs: 'text/javascript',
  json: 'application/json', map: 'application/json', webmanifest: 'application/manifest+json',
  txt: 'text/plain', xml: 'application/xml', svg: 'image/svg+xml', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg',
  webp: 'image/webp', avif: 'image/avif', gif: 'image/gif', ico: 'image/x-icon', woff: 'font/woff', woff2: 'font/woff2',
  ttf: 'font/ttf', otf: 'font/otf', wasm: 'application/wasm', mp4: 'video/mp4', webm: 'video/webm', mp3: 'audio/mpeg',
  pdf: 'application/pdf', zip: 'application/zip',
};

export function portNumber(value) {
  check(/^\d+$/.test(value) && Number(value) > 0 && Number(value) <= 65535, '请提供有效的预览端口');
  return Number(value);
}

export function previewServer(directory, examples = false) {
  const root = plain(directory);
  return createServer((request, response) => {
    const finish = code => { response.writeHead(code); response.end(); };
    if (!['GET', 'HEAD'].includes(request.method)) return finish(405);
    try {
      const pathname = decodeURIComponent(request.url.split('?')[0]);
      if (!pathname.startsWith('/') || pathname.startsWith('//') || /[\\:\x00-\x1f]/.test(pathname) || pathname.split('/').includes('..')) return finish(400);
      if (examples && !/^\/(?:examples\/(?:components|layouts)|assets\/(?:components|website-base|demo))\//.test(pathname)) return finish(404);
      let file = path.resolve(root, '.' + pathname);
      if (!inside(root, file)) return finish(403);
      if (stat(plain(file))?.isDirectory()) {
        if (!pathname.endsWith('/')) {
          response.setHeader('Location', encodeURI(pathname + '/'));
          return finish(301);
        }
        file = plain(path.join(file, 'index.html'));
      }
      const info = stat(file);
      if (!info?.isFile()) return finish(404);
      const ext = path.extname(file).slice(1).toLowerCase();
      const type = Object.hasOwn(types, ext) ? types[ext] : 'application/octet-stream';
      response.setHeader('Content-Type', type + (type.startsWith('text/') ? '; charset=utf-8' : ''));
      response.setHeader('Content-Length', info.size);
      response.setHeader('Cache-Control', 'no-store');
      response.setHeader('X-Content-Type-Options', 'nosniff');
      if (request.method === 'HEAD') return finish(200);
      const stream = fs.createReadStream(file, { flags: fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW ?? 0) });
      stream.on('error', () => response.destroy());
      response.on('close', () => stream.destroy());
      stream.pipe(response);
    } catch (error) { finish(error instanceof URIError ? 400 : 403); }
  });
}

export function serve(root, port, examples = false) {
  previewServer(root, examples).listen(port, '127.0.0.1', () => console.log(`预览 ${path.basename(root)} http://127.0.0.1:${port}`));
}

if (import.meta.main) {
  if (['-h', '--help'].includes(process.argv[2])) console.log('node scripts/serve.mjs [port]');
  else serve(ROOT, portNumber(process.argv[2] ?? '8765'), true);
}
