import path from 'node:path';
import { ROOT, check, cli, object, options, parseJson, plain, readJson, readText, stat } from './io.mjs';
import { approved } from './content_exceptions.mjs';

// 只认唯一完整的机器块，未填写的模板不能充当项目事实。
export function marker(doc, name, optional = false) {
  const matches = [...doc.matchAll(new RegExp('<!--\\s*' + name + '\\s*(\\{.*?\\})\\s*-->', 'gs'))];
  if (optional && !matches.length) return null;
  check(matches.length === 1, `exactly one ${name} marker required`);
  return parseJson(matches[0][1]);
}

export const exact = (v, keys) => object(v) && Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v, k));
export function fields(value, keys, label) {
  check(exact(value, keys), label + ' requires exact fields: ' + keys.join(', '));
  return value;
}
export function text(value, label) {
  check(typeof value === 'string' && value.trim(), label + ' must be nonempty');
  return value.trim();
}
export function version(value, label) {
  check(value === 1, label + ' requires schemaVersion 1');
}

export function catalog(root) {
  const data = readJson(path.join(root, 'contracts/page-blueprints.json'));
  const quality = readJson(path.join(root, 'contracts/block-quality.json'));
  fields(quality, ['schemaVersion', 'families', 'homes'], 'block quality catalog');
  version(quality.schemaVersion, 'block quality catalog');
  for (const [key, group, field] of [['families', data.families, 'blocks'], ['homes', data.types, 'home']]) {
    const families = Object.keys(group).filter(k => k !== 'home');
    fields(quality[key], families, key);
    for (const family of families) {
      const ids = group[family][field].map(b => b.id);
      const rules = fields(quality[key][family], ids, 'quality blocks');
      for (const id of ids) {
        const rule = fields(rules[id], ['minimum', 'layoutRule'], 'block quality');
        text(rule.layoutRule, 'layout rule');
        check(Array.isArray(rule.minimum) && rule.minimum.length, 'block quality requires minimum criteria');
        const seen = new Set();
        for (const item of rule.minimum) {
          fields(item, ['id', 'kind', 'requirement'], 'minimum criterion');
          const key = text(item.id, 'criterion id');
          check(!seen.has(key) && ['body', 'media', 'control', 'heading'].includes(item.kind), 'invalid or duplicate minimum criterion');
          seen.add(key);
          text(item.requirement, 'criterion requirement');
        }
      }
    }
  }
  return { ...data, quality };
}

export function blueprint(data, siteType, family) {
  check(Object.hasOwn(data.types, siteType) && Object.hasOwn(data.families, family), 'unknown site type or family');
  const entry = data.families[family], site = data.types[siteType], home = family === 'home';
  const rules = home ? data.quality.homes[siteType] : data.quality.families[family];
  const blocks = (home ? site.home : entry.blocks).map(item => {
    const block = { ...item, ...site.overrides?.[family]?.[item.id] };
    const { minimum, layoutRule } = rules[item.id];
    return { ...block, minimum: minimum.map(rule => ({ ...rule,
      requirement: rule.requirement === '$display' ? block.display : rule.requirement })),
      layoutRule: layoutRule === '$layout' ? block.layout : layoutRule };
  });
  return { ...entry, focus: site.focus[family], blocks };
}

export function pagePlan(root, doc, profile, families) {
  const value = marker(doc, 'harness-page-blocks:v1');
  fields(value, ['schemaVersion', 'siteType', 'families'], 'page blocks');
  version(value.schemaVersion, 'page blocks');
  check(value.siteType === profile.siteType, 'page blocks siteType must match profile');
  const selected = Object.keys(families.families).filter(k => families.families[k] !== 'omit');
  check(exact(value.families, selected), 'page blocks must cover exactly the selected families');
  const data = catalog(root);
  for (const [family, plan] of Object.entries(value.families)) {
    fields(plan, ['focus', 'conditions', 'blocks'], 'family plan');
    text(plan.focus, 'type-specific focus');
    const specs = blueprint(data, profile.siteType, family).blocks;
    const conditional = specs.filter(b => b.requirement === 'conditional').map(b => b.id);
    check(exact(plan.conditions, conditional), family + ': decide all conditional blocks');
    const enabled = new Set();
    for (const [key, decision] of Object.entries(plan.conditions)) {
      fields(decision, ['enabled', 'reason'], 'condition');
      check(typeof decision.enabled === 'boolean', 'condition enabled must be boolean');
      text(decision.reason, 'condition reason');
      if (decision.enabled) enabled.add(key);
    }
    if (family === 'home') {
      const resources = profile.siteType === 'marketing' && selected.some(k => ['articles', 'news', 'help-center'].includes(k));
      const news = profile.siteType === 'corporate' && selected.includes('news');
      check((!resources || enabled.has('resources')) && (!news || enabled.has('news')),
        'selected columns require the corresponding home resource/news block');
    }
    const required = specs.filter(b => b.requirement === 'required' || enabled.has(b.id) ||
      (b.requirement === 'complete' && families.families[family] === 'complete')).map(b => b.id);
    const allowed = specs.filter(b => !conditional.includes(b.id) || enabled.has(b.id)).map(b => b.id);
    check(Array.isArray(plan.blocks) && plan.blocks.length, family + ': blocks must be nonempty');
    const seen = new Set();
    for (const block of plan.blocks) {
      fields(block, ['id', 'content', 'layout', 'media', 'mobile'], 'planned block');
      check(allowed.includes(block.id) && !seen.has(block.id), family + ': unknown, inactive or duplicate block');
      seen.add(block.id);
      for (const key of ['content', 'layout', 'media', 'mobile']) text(block[key], [family, block.id, key].join('/'));
    }
    const missing = required.filter(k => !seen.has(k)).sort();
    check(!missing.length, family + ': missing required blocks: ' + missing.join(', '));
  }
  return value;
}

export function visualIntent(doc) {
  const value = marker(doc, 'harness-visual-intent:v1');
  fields(value, ['schemaVersion', 'keywords', 'selectionSource', 'brand', 'mode'], 'visual intent');
  version(value.schemaVersion, 'visual intent');
  check(['choose-first', 'draft-first'].includes(value.mode), 'visual mode must be selected');
  text(value.selectionSource, 'actual user keyword selection source');
  fields(value.brand, ['status', 'input', 'decision'], 'brand');
  check(['provided', 'none', 'delegated', 'asked-unprovided'].includes(value.brand.status),
    'brand color must be collected or explicitly delegated');
  for (const key of ['input', 'decision']) text(value.brand[key], 'brand ' + key);
  check(Array.isArray(value.keywords) && value.keywords.length >= 4, 'at least four selected visual keywords required');
  const seen = new Set();
  for (const item of value.keywords) {
    fields(item, ['term', 'dimension', 'application'], 'visual keyword');
    const term = text(item.term, 'keyword').toLowerCase();
    check(!seen.has(term), 'visual keywords must be distinct');
    seen.add(term);
    check(['style', 'layout', 'color', 'graphics', 'emotion', 'avoid'].includes(item.dimension), 'unknown visual keyword dimension');
    text(item.application, 'keyword implementation meaning');
  }
  return value;
}

export function demoRegistry(root, doc, readiness, required = false) {
  const value = marker(doc, 'harness-demo-content:v1', !required);
  if (!value) return { schemaVersion: 1, items: [] };
  fields(value, ['schemaVersion', 'items'], 'demo registry');
  version(value.schemaVersion, 'demo registry');
  check(Array.isArray(value.items), 'demo items must be a list');
  const ids = new Set([...readiness.followUpQuestions, ...readiness.mustChange].map(i => i.id));
  const seen = new Set(), mapped = new Set();
  const kinds = ['copy', 'article', 'case', 'partner', 'identity', 'pricing', 'download', 'release',
    'policy', 'contact', 'interface', 'media', 'job', 'help'];
  for (const item of value.items) {
    fields(item, ['id', 'kind', 'status', 'readinessIds', 'sourcePaths', 'artifactPaths', 'values', 'replacement'], 'demo item');
    const key = text(item.id, 'demo id');
    check(!seen.has(key), 'demo ids must be unique');
    seen.add(key);
    check(kinds.includes(item.kind) && ['simulated', 'replaced', 'removed'].includes(item.status), 'unsupported demo kind or status');
    for (const field of ['readinessIds', 'sourcePaths', 'artifactPaths', 'values']) {
      const list = item[field];
      check(Array.isArray(list) && list.every(v => typeof v === 'string' && v.trim()), `demo ${field} must be a string list`);
      check(new Set(list).size === list.length, `demo ${field} must be unique`);
    }
    check(item.readinessIds.length && item.readinessIds.every(id => ids.has(id) && !mapped.has(id)),
      'demo item requires unique linked follow-up/mustChange IDs');
    item.readinessIds.forEach(id => mapped.add(id));
    check(item.sourcePaths.length && item.artifactPaths.length, 'demo item requires source and artifact paths');
    for (const file of [...item.sourcePaths, ...item.artifactPaths]) {
      check(!/[\\:]/.test(file) && file.split('/').every(p => !['', '.', '..'].includes(p)),
        'demo paths must be project/artifact relative without wildcards');
      check(!/[*?\[\]]/.test(file), 'demo paths must not contain wildcards');
    }
    text(item.replacement, 'demo replacement instructions');
  }
  return value;
}

// 仅点名的模拟条目可豁免真实材料替换，视觉问题等开放项仍需处理。
export function contentGate(root, doc, readiness, mode, purpose = 'content-acceptance') {
  const registry = demoRegistry(root, doc, readiness, mode === 'demo');
  const simulated = registry.items.filter(e => e.status === 'simulated');
  const approvedIds = approved(root, doc, registry, purpose);
  check(mode === 'demo' || simulated.every(e => approvedIds.has(e.id)),
    'formal content still contains registered simulated items without an applicable explicit exception');
  const allowed = new Set(simulated.flatMap(e => e.readinessIds));
  const opened = ['followUpQuestions', 'mustChange', 'previewAdjustments'].flatMap(k =>
    readiness[k].filter(i => i.status === 'open' && (k === 'previewAdjustments' || !allowed.has(i.id))).map(i => i.id));
  check(!opened.length, 'local content readiness contains open items: ' + opened.join(', '));
  const contacts = new Map();
  for (const entry of simulated) {
    for (const source of entry.sourcePaths) check(stat(plain(path.join(root, source)))?.isFile(), 'demo source must exist: ' + source);
    if (entry.kind !== 'contact') continue;
    check(entry.values.every(v => /^[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+\.invalid$/.test(v)),
      'demo contact exceptions only allow exact .invalid email text');
    for (const file of entry.artifactPaths) contacts.set(file, new Set([...(contacts.get(file) ?? []), ...entry.values]));
  }
  return [registry, contacts];
}

if (import.meta.main) cli(() => {
  const args = options(['type', 'family', 'check-visual']);
  if (args['check-visual']) {
    check(!args.type && !args.family, '--check-visual cannot be combined with type/family');
    visualIntent(readText(args['check-visual']));
    return 'Visual input structure validated; user source and visual quality still require review.';
  }
  check(args.type && args.family, 'provide --type and --family, or --check-visual');
  return blueprint(catalog(ROOT), args.type, args.family);
}, console.error);
