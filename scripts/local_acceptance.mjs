import { isIP } from 'node:net';
import { check, readText, stat } from './io.mjs';
import { exact } from './site_quality.mjs';
import { projectPath, identity, nonempty } from './audit_records.mjs';
import { anchors } from './html.mjs';
import { reviewBlocks } from './block_review.mjs';

export const localChecks = ['content', 'page-coverage', 'module-components', 'visual-design', 'navigation',
  'responsive', 'accessibility', 'seo', 'system-outputs', 'analytics', 'performance', 'build'];
export const deferredChecks = ['production-delivery', 'deployment', 'analytics-provider-receipt', 'external-integrations'];

export function previewOrigin(value) {
  const parts = typeof value === 'string' && /^(https?):\/\/(localhost|127\.[\d.]+|\[[\da-f:]+\])(?::([1-9]\d*))?$/.exec(value);
  check(parts, 'previewOrigin must be an exact local HTTP(S) origin without path or credentials');
  const [, , host, port] = parts;
  check((!port || +port <= 65535) && (host === 'localhost' || (isIP(host) === 4 && host.startsWith('127.')) ||
    (host.startsWith('[') && new URL(value).hostname === '[::1]')), 'previewOrigin must use localhost or a loopback IP');
  return value;
}

function coverage(output, entries, plan, profile, blocks) {
  const families = Object.keys(plan.families);
  const required = new Set();
  for (const family of families) {
    for (const language of profile.languages) {
      if (blocks) for (const block of plan.families[family].blocks) required.add([family, block.id, language].join(':'));
      else required.add([family, language].join(':'));
    }
  }
  check(Array.isArray(entries) && (blocks || entries.length), blocks ? 'blockCoverage must be a list' : 'local pages must be a nonempty list');
  const targets = new Set(), parsed = new Map();
  const fields = ['familyId', 'language', 'path', 'anchor'];
  if (blocks) fields.push('blockId');
  for (const item of entries) {
    check(exact(item, fields), 'coverage requires the exact supported fields');
    const { familyId, blockId, language, path: relative, anchor } = item;
    check(families.includes(familyId), 'local page family must be selected in structure.md');
    check(profile.languages.includes(language), 'local page language must be configured');
    const key = blocks ? [familyId, blockId, language].join(':') : [familyId, language].join(':');
    if (blocks) check(typeof blockId === 'string' && required.has(key), 'unknown or duplicate block coverage');
    required.delete(key);
    const file = projectPath(output, relative);
    check(stat(file).isFile() && /\.html$/i.test(file), 'local page path must identify an actual artifact HTML file');
    check((!blocks && anchor === null) || (nonempty(anchor) && !/\s/.test(anchor)), 'coverage requires a nonempty anchor');
    const id = identity(file) + '#' + (anchor ?? '');
    check(!targets.has(id), blocks ? 'different blocks must have distinct targets' : 'local page targets must be distinct; use actual section anchors for shared pages');
    targets.add(id);
    if (!parsed.has(file)) {
      const doc = readText(file);
      check(doc.trim(), 'local page is empty: ' + relative);
      parsed.set(file, anchors(doc));
    }
    check(anchor === null || parsed.get(file).get(anchor) === 1, 'coverage anchor must exist exactly once: ' + relative + '#' + anchor);
  }
  check(!required.size, (blocks ? 'block coverage is incomplete: ' : 'local page coverage is incomplete: ') + [...required].sort().join(', '));
}

export function checkLocal(root, output, report, manifest, plan, profile, registry) {
  for (const entry of registry.items) {
    if (entry.status === 'removed') continue;
    for (const file of entry.artifactPaths) check(stat(projectPath(output, file)).isFile(), 'demo registry artifact path must be a file');
  }
  coverage(output, report.pages, plan, profile, false);
  coverage(output, report.blockCoverage, plan, profile, true);
  reviewBlocks(root, output, plan, report.blockCoverage, manifest, report.checks);
  const pending = new Set(deferredChecks);
  check(Array.isArray(report.deferred), 'local deferred must be a list');
  for (const item of report.deferred) {
    check(exact(item, ['id', 'reason']) && pending.delete(item.id), 'only external validation may be deferred, with unique supported IDs');
    check(nonempty(item.reason) && item.reason.trim() !== '说明本项为何后置或不适用，不表示通过。',
      `replace template deferred reason for ${item.id} with the actual reason`);
  }
  check(!pending.size, 'local report must explicitly defer every external validation category');
}
