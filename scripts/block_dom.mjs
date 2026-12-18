import path from 'node:path';
import { tokens, voidTags } from './html.mjs';
import { check, inside, plain, stat } from './io.mjs';

export const normalize = text => text.trim().replace(/\s+/g, ' ');
const excluded = new Set('h1 h2 h3 h4 h5 h6 a button input select option summary nav'.split(' '));

class Element {
  constructor(tag, attrs = {}, parent = null) {
    this.tag = tag;
    this.attrs = attrs;
    this.parent = parent;
    this.children = [];
    const style = (attrs.style ?? '').toLowerCase().replace(/\s+/g, '');
    this.hidden = !!parent?.hidden || ['head', 'script', 'style', 'template', 'noscript'].includes(tag) ||
      'hidden' in attrs || attrs['aria-hidden'] === 'true' || /(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)/.test(style);
    this.excluded = !!parent?.excluded || excluded.has(tag);
  }
  within(scope) {
    for (let node = this; node; node = node.parent) if (node === scope) return true;
    return false;
  }
  *nodes() {
    if (this.hidden) return;
    yield this;
    for (const child of this.children) if (child instanceof Element) yield* child.nodes();
  }
  text(kind) {
    if (this.hidden || (kind === 'body' && this.excluded)) return '';
    if (kind === 'heading') {
      return normalize([...this.nodes()].filter(n => /^h[1-6]$/.test(n.tag)).map(n => n.text('visible')).join(' '));
    }
    const parts = ['body', 'visible'].includes(kind) ? [] : [this.attrs.alt, this.attrs['aria-label']];
    for (const child of this.children) parts.push(typeof child === 'string' ? child : child.text(kind));
    return normalize(parts.join(' '));
  }
}

export class Document {
  constructor(source) {
    let current = new Element('document');
    this.ids = new Map();
    for (const { tag, attrs, end, text } of tokens(source)) {
      if (tag) {
        const node = new Element(tag, attrs, current);
        current.children.push(node);
        if ('id' in attrs) this.ids.set(attrs.id, this.ids.has(attrs.id) ? null : node);
        if (!voidTags.has(tag)) current = node;
      } else if (end) {
        for (let node = current; node.parent; node = node.parent) {
          if (node.tag === end) { current = node.parent; break; }
        }
      } else if (text) current.children.push(text);
    }
  }
  anchor(id) {
    const node = this.ids.get(id);
    check(node, 'review target must exist exactly once: ' + id);
    return node;
  }
}

export function hasControl(node) {
  for (const { tag, attrs } of node.nodes()) {
    if (tag === 'a' && !['', '#'].includes((attrs.href ?? '').trim())) return true;
    if (['button', 'select', 'textarea', 'summary'].includes(tag) || (tag === 'input' && attrs.type !== 'hidden')) return true;
  }
  return false;
}

export function hasMedia(node, html, artifact) {
  for (const child of node.nodes()) {
    const { tag, attrs } = child;
    if (tag === 'img' && attrs.alt?.trim() && attrs.src?.trim()) {
      if (/^(?:https?:|data:|\/\/)/i.test(attrs.src)) return true;
      const src = decodeURIComponent(attrs.src.split(/[?#]/)[0]);
      const file = src.startsWith('/') ? path.resolve(artifact, '.' + src) : path.resolve(path.dirname(html), src);
      if (inside(artifact, file) && stat(plain(file))?.isFile()) return true;
    }
    if (tag === 'svg' && child.text() && [...child.nodes()].some(n => ['path', 'rect', 'circle', 'line', 'text', 'polygon', 'use'].includes(n.tag))) return true;
    if (['figure', 'video', 'canvas'].includes(tag) || attrs.role === 'img') {
      if (child.text('body') && child.children.filter(n => n instanceof Element && n.text('body')).length >= 2) return true;
      if (tag === 'video' && (attrs.src || [...child.nodes()].some(n => n.tag === 'source' && n.attrs.src))) return true;
    }
  }
  return false;
}
