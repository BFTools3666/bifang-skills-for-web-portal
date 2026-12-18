import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual as equal } from 'node:util';
import { ROOT, canonical, check, decode, options, plain, readText, sha256, stat } from './io.mjs';
import { demoRegistry, fields, marker, text, version } from './site_quality.mjs';

const uses = ['content-acceptance', 'publication'];

// 授权记录本身不参与内容摘要，避免将摘要写入同一份文档后立刻失效。
export function snapshot(root, entry) {
  const sourceFiles = entry.sourcePaths.map(file => {
    const source = plain(path.join(root, file));
    check(stat(source)?.isFile(), 'exception source must exist: ' + file);
    let raw = fs.readFileSync(source);
    if (file === 'docs/site/content.md') raw = decode(raw).replace(/<!--\s*harness-content-exceptions:v1\s*\{.*?\}\s*-->/gs, '').trim();
    return { path: file, sha256: sha256(raw) };
  });
  return { itemSha256: sha256(canonical(entry)), sourceFiles };
}

export function approved(root, doc, registry, purpose) {
  check(uses.includes(purpose), 'unsupported content exception purpose');
  const data = marker(doc, 'harness-content-exceptions:v1', true);
  const allowed = new Set();
  if (!data) return allowed;
  fields(data, ['schemaVersion', 'items'], 'content exceptions');
  version(data.schemaVersion, 'content exceptions');
  check(Array.isArray(data.items), 'content exception items must be a list');
  const entries = new Map(registry.items.map(e => [e.id, e]));
  const seen = new Set(), active = new Set();
  for (const item of data.items) {
    fields(item, ['id', 'demoId', 'status', 'uses', 'userInstruction', 'instructionSource', 'confirmedOn', 'snapshot'], 'content exception');
    const key = text(item.id, 'exception id');
    check(!seen.has(key), 'duplicate content exception id');
    seen.add(key);
    const { demoId, status, confirmedOn } = item;
    text(demoId, 'exception demoId');
    check(['active', 'revoked'].includes(status), 'exception status must be active or revoked');
    check(Array.isArray(item.uses) && item.uses.length && item.uses.every(k => uses.includes(k)) &&
      item.uses.length === new Set(item.uses).size, 'exception uses must name supported unique purposes');
    for (const key of ['userInstruction', 'instructionSource', 'confirmedOn']) text(item[key], 'exception ' + key);
    check(/^\d{4}-\d\d-\d\d$/.test(confirmedOn) && Number.isFinite(Date.parse(confirmedOn)) &&
      new Date(confirmedOn).toISOString().slice(0, 10) === confirmedOn, 'exception confirmedOn requires ISO date');
    fields(item.snapshot, ['itemSha256', 'sourceFiles'], 'exception snapshot');
    if (status === 'revoked') continue;
    check(entries.get(demoId)?.status === 'simulated', 'active exception must reference a simulated item');
    check(!active.has(demoId), 'only one active exception per simulated item');
    active.add(demoId);
    check(equal(item.snapshot, snapshot(root, entries.get(demoId))), 'content exception is stale: ' + demoId);
    if (item.uses.includes(purpose) && item.uses.includes('content-acceptance')) allowed.add(demoId);
  }
  return allowed;
}

if (import.meta.main) {
  try {
    const args = options(['project-root', 'snapshot']);
    const root = args['project-root'] ?? ROOT;
    const doc = readText(path.join(root, 'docs/site/content.md'));
    const registry = demoRegistry(root, doc, marker(doc, 'harness-content-readiness:v1'), true);
    const entry = registry.items.find(e => e.id === args.snapshot);
    check(entry?.status === 'simulated', 'snapshot requires an existing simulated item');
    console.log(JSON.stringify(snapshot(root, entry), null, 2));
  } catch (error) {
    console.log(JSON.stringify({ error: error.message }));
    process.exitCode = 1;
  }
}
