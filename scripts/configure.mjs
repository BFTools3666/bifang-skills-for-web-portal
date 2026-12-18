import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, check, cli, decode, jsonBytes, object, options, parseJson, plain, readJson, stat, writeChecked } from './io.mjs';
import { validate } from './validate_harness.mjs';

// 校验其他事实和来源锁，仅允许修改点名的一个配置文件。
export function update(root, file, normalize, proposed, apply, repair = false) {
  const errors = validate(root, file);
  check(!errors.length, 'invalid project: ' + errors.join('; '));
  check(readJson(path.join(root, 'harness.json')).kind === 'project', 'configure is only available in a downstream project');
  const target = plain(path.join(root, file));
  const original = repair && !stat(target) ? null : fs.readFileSync(target);
  let before;
  if (original) {
    try { before = parseJson(decode(original)); }
    catch (error) { if (!repair) throw error; }
  }
  const config = normalize(proposed, before);
  const changes = object(before) ? Object.fromEntries(
    [...new Set([...Object.keys(before), ...Object.keys(config)])]
      .filter(key => !equal(before[key], config[key]))
      .map(key => [key, { before: before[key] ?? null, after: config[key] ?? null }]),
  ) : { configuration: { before: original ? 'invalid' : 'missing', after: config } };
  if (apply && Object.keys(changes).length) {
    writeChecked(target, jsonBytes(config), original, repair ? 'analytics configuration' : 'profile');
  }
  return { status: apply ? 'configured' : 'preview', changes, config };
}

export function run(field, configure) {
  cli(() => {
    const args = options(['project-root', field], ['apply']);
    check(args[field], 'required: --' + field);
    return configure(args['project-root'] ?? ROOT, readJson(args[field]), args.apply);
  });
}
