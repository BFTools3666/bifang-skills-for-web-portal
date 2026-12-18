// 站点工具共享的文件边界和命令行约定。所有相对项目路径都从调用者指定的根开始。
import fs from 'node:fs';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { parseArgs } from 'node:util';

export const ROOT = path.dirname(import.meta.dirname);
export const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
export const sha256 = data => createHash('sha256').update(data).digest('hex');
export const jsonBytes = value => Buffer.from(JSON.stringify(value, null, 2) + '\n');
export const decode = bytes => new TextDecoder('utf-8', { fatal: true }).decode(bytes);
export function stat(file) {
  try { return fs.lstatSync(file, { throwIfNoEntry: false }); }
  catch (error) {
    // 预检时上级路径可能已被普通文件占用，由调用者报告该路径的冲突。
    if (error.code !== 'ENOTDIR') throw error;
    return undefined;
  }
}
export const inside = (root, file) => {
  const relative = path.relative(root, file);
  return relative !== '..' && !relative.startsWith('..' + path.sep) && !path.isAbsolute(relative);
};

export function check(condition, message) {
  if (!condition) throw new Error(message);
}

// lstat 能识别失效的软链接及 Windows 目录联接。新文件的父目录也须逐级检查。
export function plain(file) {
  const absolute = path.resolve(file);
  const root = path.parse(absolute).root;
  let current = root;
  for (const part of absolute.slice(root.length).split(path.sep)) {
    current = path.join(current, part);
    const info = stat(current);
    if (!info) break;
    check(!info.isSymbolicLink(), 'linked or reparse path is not allowed: ' + current);
    if (!info.isDirectory()) break;
  }
  return absolute;
}

export const readText = file => decode(fs.readFileSync(plain(file)));
export const readJson = file => parseJson(readText(file));

// JSON.parse 会悄悄保留同名字段的最后一个值。语法检查后逐层检查键，包括转义后的同名键。
export function parseJson(text) {
  const value = JSON.parse(text, (key, v, ctx) => {
    if (['schemaVersion', 'markerVersion', 'exitCode'].includes(key) && typeof v === 'number') {
      check(/^-?\d+$/.test(ctx.source), key + ' must be an integer');
    }
    return v;
  });
  const objects = [];
  for (const [token] of text.matchAll(/"(?:\\.|[^"\\])*"\s*:?|[{}]/g)) {
    if (token === '{') objects.push(new Set());
    else if (token === '}') objects.pop();
    else if (token.endsWith(':')) {
      const key = JSON.parse(token.slice(0, -1));
      const keys = objects.at(-1);
      check(!keys.has(key), 'duplicate JSON field: ' + key);
      keys.add(key);
    }
  }
  return value;
}

export function canonical(value) {
  return JSON.stringify(value, (_, v) => object(v)
    ? Object.fromEntries(Object.keys(v).sort().map(key => [key, v[key]])) : v);
}

// 先在同目录准备内容。新增用硬链接排他发布，替换前重新比对原字节。
export function writeChecked(file, data, original, label = file) {
  plain(file);
  const temp = path.join(path.dirname(file), '.' + randomUUID() + '.tmp');
  const fd = fs.openSync(temp, 'wx', stat(file)?.mode ?? 0o600);
  try {
    try { fs.writeFileSync(fd, data); } finally { fs.closeSync(fd); }
    plain(file);
    if (original === null) {
      try { fs.linkSync(temp, file); } catch (error) {
        if (error.code === 'EEXIST') throw new Error(label + ' appeared during update; refusing overwrite');
        throw error;
      }
    } else {
      check(stat(file)?.isFile() && fs.readFileSync(file).equals(original),
        label + ' changed during update; refusing overwrite');
      fs.renameSync(temp, file);
    }
  } finally {
    fs.rmSync(temp, { force: true });
  }
}

export function options(strings = [], flags = [], multiple = [], args = process.argv.slice(2)) {
  const options = {};
  for (const key of strings) options[key] = { type: 'string' };
  for (const key of flags) options[key] = { type: 'boolean' };
  for (const key of multiple) options[key] = { type: 'string', multiple: true };
  if (args.includes('--help') || args.includes('-h')) {
    const command = path.basename(process.argv[1]);
    const subcommand = command === 'snapshot_site.mjs' ? ' ' + process.argv[2] : '';
    const usage = Object.entries(options).map(([name, spec]) => {
      const value = spec.type === 'string' ? ' <value>' : '';
      return '[--' + name + value + ']' + (spec.multiple ? '...' : '');
    });
    console.log('node scripts/' + command + subcommand + ' ' + usage.join(' '));
    if (flags.includes('apply')) console.log('默认只预览。加 --apply 后写入。');
    process.exit(0);
  }
  return parseArgs({ args, options }).values;
}

export function cli(run, stream = console.log) {
  try {
    const result = run();
    if (result !== undefined) console.log(typeof result === 'string' ? result : JSON.stringify(result, null, 2));
  } catch (error) {
    stream(JSON.stringify({ status: 'failed', reason: error.message }));
    process.exitCode = 1;
  }
}
