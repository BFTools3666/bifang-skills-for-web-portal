"""提取区块内的静态内容证据；不把源码存在当作浏览器可见或视觉合格。"""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote
import re

VOID = set("area base br col embed hr img input link meta param source track wbr".split())
IGNORED = set("head script style template noscript".split())
BODY_EXCLUDED = set("h1 h2 h3 h4 h5 h6 a button input select option summary nav".split())


class Node:
    """保留真实父子关系，使区块不能借用其他区域的正文或媒体。"""
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent = tag, dict(attrs), parent
        self.children = []

    def hidden(self):
        node = self
        while node:
            style = re.sub(r"\s+", "", node.attrs.get("style", "").lower())
            if (node.tag in IGNORED or "hidden" in node.attrs or
                    node.attrs.get("aria-hidden") == "true" or
                    re.search(r"(?:^|;)(?:display:none|visibility:hidden)(?:!important)?(?:;|$)", style)):
                return True
            node = node.parent
        return False

    def within(self, ancestor):
        node = self
        while node:
            if node is ancestor:
                return True
            node = node.parent
        return False

    def nodes(self):
        if self.hidden():
            return
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.nodes()

    def text(self, body=False):
        if self.hidden() or (body and self.tag in BODY_EXCLUDED):
            return ""
        ancestor = self.parent
        while body and ancestor:
            if ancestor.tag in BODY_EXCLUDED:
                return ""
            ancestor = ancestor.parent
        parts = []
        if not body:
            parts.extend(self.attrs.get(k, "") for k in ("alt", "aria-label"))
        for child in self.children:
            parts.append(child.text(body) if isinstance(child, Node) else child)
        return normalize(" ".join(parts))


def normalize(value):
    """合并排版空白，不使用字数阈值评价正文。"""
    return " ".join(value.split())


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.current, self.ids = self.root, {}
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if "id" in node.attrs:
            self.ids.setdefault(node.attrs["id"], []).append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, data):
        self.current.children.append(data)

    def anchor(self, name):
        matches = self.ids.get(name, [])
        if len(matches) != 1:
            raise ValueError(f"review target must exist exactly once: {name}")
        return matches[0]


def heading_text(node):
    """仅提取可见标题正文，aria-label、隐藏子节点和普通段落不能冒充标题。"""
    def visible_text(item):
        if item.hidden():
            return ""
        return " ".join(visible_text(c) if isinstance(c, Node) else c for c in item.children)
    return normalize(" ".join(visible_text(n) for n in node.nodes()
                              if n.tag in {"h1", "h2", "h3", "h4", "h5", "h6"}))


def has_control(node):
    """仅证明控件结构存在，真实操作及目标状态仍需验收。"""
    for child in node.nodes():
        if child.tag == "a" and child.attrs.get("href", "").strip() not in ("", "#"):
            return True
        if child.tag in {"button", "select", "textarea", "summary"}:
            return True
        if child.tag == "input" and child.attrs.get("type", "text") != "hidden":
            return True
    return False


def has_media(node, html_path: Path, artifact: Path):
    """允许共享图、SVG和有内容的概念面板；空框和明显装饰不能充当演示。"""
    for child in node.nodes():
        if child.tag == "img" and child.attrs.get("alt", "").strip():
            src = child.attrs.get("src", "")
            if not src.strip():
                continue
            parsed = urlsplit(src)
            if parsed.scheme in ("https", "http", "data") or parsed.netloc:
                return True  # 远程资源实际加载由浏览器证据确认。
            decoded = unquote(parsed.path)
            target = artifact / decoded.lstrip("/") if decoded.startswith("/") else html_path.parent / decoded
            target = target.resolve()
            if target.is_relative_to(artifact.resolve()) and target.is_file():
                return True
        if child.tag == "svg" and child.text() and any(n.tag in {"path", "rect", "circle", "line", "text", "polygon", "use"} for n in child.nodes()):
            return True
        if child.tag in {"figure", "video", "canvas"} or child.attrs.get("role") == "img":
            # 结构化HTML示意需有正文和至少两个有内容的子元素，不能空div写个aria-label。
            substantive = [n for n in child.children if isinstance(n, Node) and n.text(True)]
            if child.text(True) and len(substantive) >= 2:
                return True
            if child.tag == "video" and (child.attrs.get("src") or any(n.tag == "source" and n.attrs.get("src") for n in child.nodes())):
                return True
    return False
