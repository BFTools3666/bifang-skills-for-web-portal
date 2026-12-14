"""核对交付产物的典型占位与施工文案；不代替人工文案、栏目和真实性审阅。"""

from __future__ import annotations

from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from harness_files import ensure_plain_path


ARTIFACT_EMAIL = re.compile(
    r"(?i)(?<![A-Z0-9._%+\-])[A-Z0-9._%+\-]+@[A-Z0-9.-]+\.[A-Z]{2,63}(?![A-Z0-9._%+\-])"
)
ARTIFACT_URL = re.compile(r"(?i)\bhttps?://[^\s<>\"']+")
ARTIFACT_PLACEHOLDERS = (
    ("Chinese organization placeholder", re.compile(
        r"(?:测试|示例|某某|(?i:X{2,}))\s*(?:的\s*)?(?:有限公司|公司|企业|品牌|科技)(?:\s*名称)?"
    )),
    ("English organization placeholder", re.compile(
        r"(?i)\b(?:Test|Demo|Example|Your)\s*(?:Company|Business|Brand)(?:\s*Name)?\b"
    )),
    ("replacement instruction placeholder", re.compile(
        r"请替换|待替换|待补(?:充|资料|内容)?|待完善|占位文案|(?i:\b(?:TBD|TODO)\b)"
    )),
    ("template token placeholder", re.compile(
        r"(?i)\{\{\s*(?:company|name|email|phone)\s*\}\}|\[\s*Company\s+Name\s*\]"
    )),
    ("Lorem ipsum placeholder", re.compile(r"(?i)\blorem\s+ipsum\b")),
    ("placeholder phone", re.compile(
        r"(?<!\d)(?:123[ .-]?456[ .-]?7890|12345678901|138[ .-]?0013[ .-]?8000|"
        r"400[ .-]?000[ .-]?0000|000[ .-]?000[ .-]?0000|"
        r"(?:\+?1[ .-]?)?\(?555\)?[ .-]?\d{3}[ .-]?\d{4}|"
        r"(\d)(?:[ .-]?\1){9,10})(?!\d)"
    )),
)


# 只拦截有明确施工语义的组合，不把“草稿”“待确认”“免费”等业务词全禁。
INTERNAL_COPY = re.compile(
    r"本地设计预览|本地预览\s*[/·|]\s*(?:暂未上线|尚未上线)|"
    r"内容草稿\s*[，,;；·]\s*下载文件尚未接入|"
    r"公开联系方式尚未提供|案例资料尚未提供|"
    r"当前资料明确了上述能力|"
    r"本站不把(?:这些)?(?:未知|未确认)信息写成(?:已验证)?承诺|"
    r"用于网站预览的文章草稿|"
    r"已选(?:文章|案例|下载)?栏目(?:已)?保留|"
    r"下载链接将由维护者后续补齐|"
    r"(?i:\blocal design preview\b|\blocal preview\s*/\s*not published\b|"
    r"\bthis article is a website preview draft\b|"
    r"\bthe selected article section is retained\b|"
    r"\bpublic contact (?:details|information|channel)\s+(?:has|have)\s+not\s+been\s+provided\b)"
)
BADGE_CLASSES = {"badge", "pill", "chip", "draft-badge", "draft-label", "draft-note"}
DRAFT_LABELS = {"草稿", "内容草稿", "draft", "content draft"}
JSON_STRING = re.compile(r'"(?:\\.|[^"\\])*"')


def _json_strings(value: object) -> list[str]:
    """只解码字符串值，不执行脚本，也不把 draft 等字段名当成发布草稿证据。"""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [item for child in value.values() for item in _json_strings(child)]
    if isinstance(value, list):
        return [item for child in value for item in _json_strings(child)]
    return []


def _script_strings(text: str) -> list[str]:
    """识别 JSON 与常见 JS 双引号字符串；动态拼接仍由人工浏览检查。"""
    try:
        return _json_strings(json.loads(text))
    except (ValueError, TypeError):
        result = []
        for match in JSON_STRING.finditer(text):
            try:
                result.append(json.loads(match.group(0)))
            except ValueError:
                continue
        return result


class _PageCopy(HTMLParser):
    """还原内联标签拆开的正文和属性；不把教程的 pre/code 示例当正文标记。"""

    BLOCKS = {"p", "div", "section", "article", "aside", "header", "footer", "nav",
              "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "br", "hr"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
            "meta", "param", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.copy: list[str] = []
        self.attributes: list[str] = []
        self.scripts: list[str] = []
        self.comments: list[str] = []
        self.frames: list[dict] = []
        self.draft_badge = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        ignored = tag in {"pre", "code", "script", "style"} or any(
            frame["ignored"] for frame in self.frames)
        if not ignored:
            self.attributes.extend(value for _, value in attrs if value)
            if tag in self.BLOCKS:
                self.copy.append("\n")
        if tag not in self.VOID:
            self.frames.append({"tag": tag, "ignored": ignored, "parts": [],
                                "badge": not ignored and bool(
                                    set((values.get("class") or "").split()) & BADGE_CLASSES)})

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.frames) - 1, -1, -1):
            if self.frames[index]["tag"] == tag:
                for frame in self.frames[index:]:
                    if frame["badge"] and "".join(frame["parts"]).strip().lower() in DRAFT_LABELS:
                        self.draft_badge = True
                del self.frames[index:]
                break
        if tag in self.BLOCKS:
            self.copy.append("\n")

    def handle_data(self, data: str) -> None:
        if any(frame["tag"] == "script" for frame in self.frames):
            self.scripts.append(data)
        if any(frame["ignored"] for frame in self.frames):
            return
        self.copy.append(data)
        for frame in self.frames:
            if frame["badge"]:
                frame["parts"].append(data)

    def handle_comment(self, data: str) -> None:
        # 施工备注也不应随最终前端文件交付；代码示例中的文字不提升为备注。
        if not any(frame["ignored"] for frame in self.frames):
            self.comments.append(data)


def _copy_samples(path: Path, text: str) -> tuple[list[str], bool]:
    """HTML 正文/属性、注释与前端 JSON/JS 都可泄漏文案；不扫描二进制语义。"""
    if path.suffix.lower() in {".html", ".htm", ".xhtml"}:
        parser = _PageCopy()
        parser.feed(text)
        parser.close()
        return (["".join(parser.copy), *parser.attributes, *parser.comments,
                 *[item for script in parser.scripts for item in _script_strings(script)]],
                parser.draft_badge)
    if path.suffix.lower() in {".json", ".js", ".mjs"}:
        return [text, *_script_strings(text)], False
    return [text], False


def _placeholder_issue(path: Path, *, allowed_origin: str | None = None,
                       demo_contacts: set[str] | None = None) -> str | None:
    """返回产物中的首个明显内容问题；内容草拟阶段不会调用最终产物门禁。"""
    content = path.read_bytes()
    if b"\0" in content:
        return None
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    samples, draft_badge = _copy_samples(path, text)
    text = unescape("\n".join((text, *samples)))
    if allowed_origin is not None:
        # 本地验收只豁免已核实的精确预览 origin；路径与查询中的占位词仍保留扫描。
        def local_reference(match: re.Match) -> str:
            raw = match.group(0)
            try:
                parsed = urlsplit(raw)
                if (not parsed.username and not parsed.password
                        and f"{parsed.scheme}://{parsed.netloc}" == allowed_origin):
                    return "https://local-preview" + raw[len(allowed_origin):]
            except ValueError:
                pass
            return raw
        text = ARTIFACT_URL.sub(local_reference, text)
    for match in ARTIFACT_EMAIL.finditer(text):
        if demo_contacts and match.group(0) in demo_contacts:
            # 邮箱只能作为静态文本；不能被构造成邮件、链接或表单外发目标。
            if re.search(r"(?i)(?:mailto:|https?://|action=[\\\"'])[^\s<>]*" +
                         re.escape(match.group(0)), text):
                return "actionable demo contact"
            continue
        local, domain = match.group(0).lower().split("@", 1)
        local_tokens = set(re.split(r"[._+\-]+", local))
        domain_labels = domain.rstrip(".").split(".")
        reserved_domain = any(
            domain == reserved or domain.endswith("." + reserved)
            for reserved in ("example.com", "example.net", "example.org")
        )
        if (reserved_domain
                or domain_labels[-1] in {"example", "test", "invalid", "localhost"}
                or local_tokens.intersection({"reserved", "example", "placeholder", "youremail"})
                or set(domain_labels).intersection({"youremail", "yourdomain", "placeholder"})):
            return "placeholder email"
    for match in ARTIFACT_URL.finditer(text):
        raw_url = match.group(0).rstrip(".,;:!?)]")
        hostname = (urlsplit(raw_url).hostname or "").lower().rstrip(".")
        labels = hostname.split(".") if hostname else []
        reserved_domain = any(
            hostname == reserved or hostname.endswith("." + reserved)
            for reserved in ("example.com", "example.net", "example.org")
        )
        if (reserved_domain or hostname in {"localhost"}
                or (labels and labels[-1] in {"example", "test", "invalid", "localhost"})
                or set(labels).intersection({"yourdomain", "placeholder"})):
            return "placeholder URL"
    for label, pattern in ARTIFACT_PLACEHOLDERS:
        if pattern.search(text):
            return label
    if draft_badge:
        return "draft publication badge"
    if any(INTERNAL_COPY.search(unescape(sample)) for sample in samples):
        return "internal production note"
    return None


def _artifact_placeholder_errors(path: Path, *, allowed_origin: str | None = None,
                                 demo_contacts: dict[str, set[str]] | None = None) -> list[str]:
    """本地与生产候选共用扫描；含路径的错误仅覆盖典型泄漏，不证明语义完整。"""
    errors: list[str] = []
    for item in sorted(path.rglob("*"), key=lambda value: value.relative_to(path).as_posix()):
        ensure_plain_path(item)
        if not item.is_file():
            continue
        issue = _placeholder_issue(item, allowed_origin=allowed_origin,
                                   demo_contacts=(demo_contacts or {}).get(item.relative_to(path).as_posix()))
        if issue is not None:
            errors.append(
                f"website artifact contains {issue}: {item.relative_to(path).as_posix()}"
            )
    return errors

