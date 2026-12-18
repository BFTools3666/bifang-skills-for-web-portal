// 只解析静态 HTML 的标签、属性和文本，不执行脚本，不加载外部资源。
const entities = { amp: '&', quot: '"', apos: "'", lt: '<', gt: '>', nbsp: '\u00a0', commat: '@',
  period: '.', colon: ':', sol: '/', Tab: '\t', NewLine: '\n', lbrace: '{', rbrace: '}', plus: '+', hyphen: '-' };
export function unescape(value) {
  return value.replace(/&(#x[\da-f]+|#\d+|[a-z]+);/gi, (raw, key) => {
    if (key[0] !== '#') return Object.hasOwn(entities, key) ? entities[key] : raw;
    const n = /^#x/i.test(key) ? parseInt(key.slice(2), 16) : Number(key.slice(1));
    return n > 0 && n <= 0x10ffff ? String.fromCodePoint(n) : '\ufffd';
  });
}

export const voidTags = new Set('area base br col embed hr img input link meta param source track wbr'.split(' '));
export function* tokens(html) {
  const pattern = /<!--[\s\S]*?(?:-->|$)|<![^>]*>|<\/?[a-z][^\s/>]*(?:[^>"']|"[^"]*"|'[^']*')*>|[^<]+|</gi;
  for (let match; (match = pattern.exec(html));) {
    const raw = match[0];
    if (raw.startsWith('<!--')) { yield { comment: raw.slice(4, -3) }; continue; }
    if (raw.startsWith('<!')) continue;
    const start = /^<(\/?)([^\s/>]+)/.exec(raw);
    if (!start) { yield { text: unescape(raw) }; continue; }
    const tag = start[2].toLowerCase();
    if (start[1]) { yield { end: tag }; continue; }
    const attrs = Object.create(null);
    for (const [, key, a, b, c] of raw.slice(start[0].length, -1).matchAll(/([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) {
      attrs[key.toLowerCase()] ??= unescape(a ?? b ?? c ?? '');
    }
    yield { tag, attrs };
    if (voidTags.has(tag)) continue;
    if (raw.endsWith('/>')) { yield { end: tag }; continue; }
    // 原始文本中的伪标签不能形成锚点。
    if (['style', 'script', 'textarea', 'title'].includes(tag)) {
      const end = new RegExp('</' + tag + '\\s*>', 'ig');
      end.lastIndex = pattern.lastIndex;
      const closing = end.exec(html);
      const text = html.slice(pattern.lastIndex, closing?.index ?? html.length);
      yield { text: ['style', 'script'].includes(tag) ? text : unescape(text) };
      pattern.lastIndex = closing ? end.lastIndex : html.length;
      yield { end: tag };
    }
  }
}

export function anchors(doc) {
  const ids = new Map();
  for (const { tag, attrs } of tokens(doc)) {
    const key = attrs?.id || (tag === 'a' && attrs.name);
    if (key) ids.set(key, (ids.get(key) ?? 0) + 1);
  }
  return ids;
}
