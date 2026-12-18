import fs from 'node:fs';
import path from 'node:path';
import { decode, plain } from './io.mjs';
import { tokens, unescape, voidTags } from './html.mjs';

const patterns = [
  ['Chinese organization placeholder', /(?:测试|示例|某某|X{2,})\s*(?:的\s*)?(?:有限公司|公司|企业|品牌|科技)(?:\s*名称)?/i],
  ['English organization placeholder', /\b(?:Test|Demo|Example|Your)\s*(?:Company|Business|Brand)(?:\s*Name)?\b/i],
  ['replacement instruction placeholder', /请替换|待替换|待补(?:充|资料|内容)?|待完善|占位文案|\b(?:TBD|TODO)\b/i],
  ['template token placeholder', /\{\{\s*(?:company|name|email|phone)\s*\}\}|\[\s*Company\s+Name\s*\]/i],
  ['Lorem ipsum placeholder', /\blorem\s+ipsum\b/i],
  ['placeholder phone', /(?<!\d)(?:123[ .-]?456[ .-]?7890|12345678901|138[ .-]?0013[ .-]?8000|400[ .-]?000[ .-]?0000|000[ .-]?000[ .-]?0000|(?:\+?1[ .-]?)?\(?555\)?[ .-]?\d{3}[ .-]?\d{4}|(\d)(?:[ .-]?\1){9,10})(?!\d)/],
];
const internal = /本地设计预览|本地预览\s*[/·|]\s*(?:暂未上线|尚未上线)|内容草稿\s*[，,;；·]\s*下载文件尚未接入|公开联系方式尚未提供|案例资料尚未提供|当前资料明确了上述能力|本站不把(?:这些)?(?:未知|未确认)信息写成(?:已验证)?承诺|用于网站预览的文章草稿|已选(?:文章|案例|下载)?栏目(?:已)?保留|下载链接将由维护者后续补齐|\blocal design preview\b|\blocal preview\s*\/\s*not published\b|\bthis article is a website preview draft\b|\bthe selected article section is retained\b|\bpublic contact (?:details|information|channel)\s+(?:has|have)\s+not\s+been\s+provided\b/i;
const blocks = new Set('p div section article aside header footer nav li ul ol h1 h2 h3 h4 h5 h6 br hr'.split(' '));
const urls = /\bhttps?:\/\/[^\s<>"']+/gi;
const emails = /(?<![\w.%+-])[\w.%+-]+@[a-z0-9.-]+\.[a-z]{2,63}(?![\w.%+-])/gi;
const reserved = host => /(^|\.)(example\.(com|net|org)|example|test|invalid|localhost)$/.test(host) ||
  host.split('.').some(k => ['yourdomain', 'placeholder'].includes(k));

function scriptStrings(source) {
  const strings = [];
  try {
    JSON.parse(source, (_, value) => { if (typeof value === 'string') strings.push(value); return value; });
  } catch {
    for (const [raw] of source.matchAll(/"(?:\\.|[^"\\])*"/g)) {
      try { strings.push(JSON.parse(raw)); } catch { /* 非 JSON 字符串仍由原文检查覆盖。 */ }
    }
  }
  return strings;
}

function samples(file, source) {
  if (/\.(json|m?js)$/i.test(file)) return [[source, ...scriptStrings(source)], false];
  if (!/\.(html?|xhtml)$/i.test(file)) return [[source], false];
  const stack = [], values = [], copy = [];
  let draft = false;
  for (const { tag, attrs, end, comment, text } of tokens(source)) {
    const ignored = stack.at(-1)?.ignored || ['pre', 'code', 'script', 'style'].includes(tag);
    if (tag) {
      if (!ignored) {
        values.push(...Object.values(attrs).filter(Boolean));
        if (blocks.has(tag)) copy.push('\n');
      }
      const badge = !ignored && /(?:^|\s)(?:badge|pill|chip|draft-badge|draft-label|draft-note)(?:\s|$)/.test(attrs.class);
      if (!voidTags.has(tag)) stack.push({ tag, ignored, badge, parts: [] });
    } else if (end) {
      const i = stack.findLastIndex(frame => frame.tag === end);
      if (i >= 0) for (const frame of stack.splice(i)) {
        if (frame.badge && /^(草稿|内容草稿|draft|content draft)$/i.test(frame.parts.join('').trim())) draft = true;
      }
      if (blocks.has(end)) copy.push('\n');
    } else if (text !== undefined) {
      if (stack.at(-1)?.tag === 'script') values.push(...scriptStrings(text));
      if (ignored) continue;
      copy.push(text);
      for (const frame of stack) if (frame.badge) frame.parts.push(text);
    } else if (!ignored) values.push(comment);
  }
  return [[copy.join(''), ...values], draft];
}

export function placeholderIssue(file, allowedOrigin = null, demoContacts) {
  const bytes = fs.readFileSync(plain(file));
  if (bytes.includes(0)) return null;
  let source;
  try { source = decode(bytes); } catch { return null; }
  const [values, draft] = samples(file, source);
  const text = unescape([source, ...values].join('\n'));
  for (const [email] of text.matchAll(emails)) {
    if (demoContacts?.has(email)) {
      if ([...text.matchAll(/(?:mailto:|https?:\/\/|action=[\\"'])[^\s<>]*/gi)].some(([s]) => s.includes(email))) return 'actionable demo contact';
      continue;
    }
    const [local, domain] = email.toLowerCase().split('@');
    if (reserved(domain) || domain.split('.').includes('youremail') ||
      local.split(/[._+-]+/).some(k => ['reserved', 'example', 'placeholder', 'youremail'].includes(k))) return 'placeholder email';
  }
  for (const [url] of text.matchAll(urls)) {
    if (allowedOrigin && url.split(/[/?#]/).slice(0, 3).join('/') === allowedOrigin) continue;
    const raw = url.replace(/[.,;:!?)\]]+$/, '');
    let host;
    try { host = new URL(raw).hostname; } catch { host = raw.split('/')[2].split(':')[0].toLowerCase(); }
    if (reserved(host.replace(/\.+$/, ''))) return 'placeholder URL';
  }
  for (const [label, pattern] of patterns) if (pattern.test(text)) return label;
  if (draft) return 'draft publication badge';
  if (values.some(value => internal.test(unescape(value)))) return 'internal production note';
  return null;
}

export function placeholderErrors(root, allowedOrigin = null, contacts = new Map()) {
  const errors = [];
  for (const entry of fs.readdirSync(plain(root), { recursive: true, withFileTypes: true })) {
    const file = plain(path.join(entry.parentPath, entry.name));
    if (!entry.isFile()) continue;
    const relative = path.relative(root, file).split(path.sep).join('/');
    const issue = placeholderIssue(file, allowedOrigin, contacts.get(relative));
    if (issue) errors.push(`website artifact contains ${issue}: ${relative}`);
  }
  return errors.sort();
}
