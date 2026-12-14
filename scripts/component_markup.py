"""纯静态组件渲染起点：输入显式本地化数据，输出完整 HTML，不读写网站或访问网络。"""
from html import escape
import json
from urllib.parse import urlsplit

def e(value):
    """所有数据在 HTML 上下文转义，不把模拟正文当模板代码执行。"""
    return escape(str(value), quote=True)

def url(value):
    """链接只接受普通相对地址或 HTTP(S)，拒绝脚本、控制字符与协议相对地址。"""
    value = str(value)
    if not value or value != value.strip() or value.startswith("//") or "\\" in value or any(ord(c) < 32 for c in value):
        raise ValueError("invalid component URL")
    if urlsplit(value).scheme.lower() not in {"", "https", "http"}:
        raise ValueError("unsupported component URL")
    return e(value)

def link(label, href, cls="", current=False):
    """生成单个真实链接；状态由调用方的当前页面事实给出。"""
    mark = ' aria-current="page"' if current else ""
    return f'<a class="{e(cls)}" href="{url(href)}"{mark}>{e(label)}</a>'

def navigation(data):
    """非模态导航与语言选择；单语言不生成语言区域。"""
    panel = e(data["id"]) + "-panel"
    items = "".join("<li>" + link(x["label"], x["href"], current=x.get("current", False)) + "</li>" for x in data["links"])
    cta = data.get("cta")
    tools = link(cta["label"], cta["href"], "wh-action wh-nav__cta") if cta else ""
    if len(data.get("languages", [])) > 1:
        languages = "".join(
            f'<li><a href="{url(x["href"])}" lang="{e(x["lang"])}" hreflang="{e(x["lang"])}"'
            + (' aria-current="true"' if x.get("current") else "") + f'>{e(x["label"])}</a></li>'
            for x in data["languages"])
        tools += f'''<details class="wh-language" data-wh-language>
<summary aria-label="{e(data["languageLabel"])}"><span aria-hidden="true">{e(data["languageCode"])}</span>
<svg class="wh-language__chevron" viewBox="0 0 16 16" aria-hidden="true"><path d="m4 6 4 4 4-4" fill="none" stroke="currentColor"/></svg></summary>
<ul class="wh-nav__languages">{languages}</ul></details>'''
    return f'''<header class="wh-site-header">
<nav class="wh-nav wh-container" data-wh-nav aria-label="{e(data["label"])}">
{link(data["title"], data["home"], "wh-nav__brand")}
<button class="wh-nav__toggle wh-action wh-action--secondary" type="button" hidden data-wh-nav-toggle aria-expanded="false" aria-controls="{panel}">
<span class="wh-sr-only" data-wh-nav-label data-open-label="{e(data["openMenu"])}" data-close-label="{e(data["closeMenu"])}">{e(data["openMenu"])}</span>
<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" stroke-width="1.5">
<path class="wh-nav__icon--open" d="M3 5h14M3 10h14M3 15h14"/><path class="wh-nav__icon--close" d="m4 4 12 12M16 4 4 16"/></svg></button>
<div id="{panel}" class="wh-nav__panel"><ul class="wh-nav__list">{items}</ul>
<div class="wh-nav__tools">{tools}</div></div></nav></header>'''

def collection(data):
    """完整列表后渐进分页；小型集合用全量 HTML，规模增大由接线指南切换生成器分页。"""
    mode = data.get("mode", "compact")
    if mode not in {"compact", "complete"}:
        raise ValueError("invalid collection mode")
    ident = e(data["id"])
    columns = int(data.get("columns", 3))
    size = int(data.get("pageSize", 12))
    if columns not in {3, 4} or size < 1:
        raise ValueError("invalid list layout")
    ids = [x["id"] for x in data["items"]]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate collection ID")
    def options(values):
        return f'<option value="">{e(data["allLabel"])}</option>' + "".join(
            f'<option value="{e(x)}">{e(x)}</option>' for x in sorted(set(values)))
    categories = options(x["category"] for x in data["items"])
    tags = options(t for x in data["items"] for t in x["tags"])
    filters = ""
    if mode == "complete":
        filters = (f'<label class="wh-field">{e(data["categoryLabel"])}<select name="category">{categories}</select></label>'
                   f'<label class="wh-field">{e(data["tagLabel"])}<select name="tag">{tags}</select></label>')
    cards = []
    for x in data["items"]:
        tag_list = "".join(f"<li>{e(t)}</li>" for t in x["tags"])
        image = (f'<img src="{url(x["image"])}" width="960" height="540" loading="lazy" alt="{e(x["alt"])}">'
                 if x.get("image") else "")
        if image:
            image = f'<a class="wh-collection-cover" href="{url(x["href"])}" aria-label="{e(x["title"])}">{image}</a>'
        cards.append(f'''<li data-collection-item data-item-id="{e(x["id"])}" data-category="{e(x["category"])}" data-tags="{e(json.dumps(x["tags"], ensure_ascii=False))}">
<article class="wh-collection-card">{image}<p class="wh-collection-meta">{e(x["category"])}</p>
<h3>{link(x["title"], x["href"])}</h3><p>{e(x["summary"])}</p>
<p class="wh-collection-meta"><span>{e(x["author"])}</span><time datetime="{e(x["date"])}">{e(x.get("dateLabel", x["date"]))}</time></p>
<ul class="wh-collection-tags">{tag_list}</ul></article></li>''')
    return f'''<section class="wh-stack" data-wh-collection="{ident}" data-page-size="{size}" data-summary="{e(data["summaryLabel"])}" data-page-label="{e(data["pageLabel"])}" data-no-results="{e(data["emptyLabel"])}" data-no-content="{e(data["noContentLabel"])}">
<h2 tabindex="-1" data-collection-heading>{e(data["title"])}</h2>
<form class="wh-collection-form" data-collection-form hidden role="search" aria-label="{e(data["searchLabel"])}">
<label class="wh-field">{e(data["searchLabel"])}<input name="q" type="search"></label>
{filters}
<button class="wh-action" type="submit">{e(data["searchButton"])}</button>
<button class="wh-action wh-action--secondary" type="button" data-collection-reset>{e(data["resetButton"])}</button></form>
<p role="status" data-collection-status hidden></p>
<div class="wh-stack" data-collection-empty{" hidden" if data["items"] else ""}><p data-collection-empty-text>{e(data["emptyLabel"] if data["items"] else data["noContentLabel"])}</p>
<button class="wh-action wh-action--secondary" type="button" data-collection-reset{" hidden" if not data["items"] else ""}>{e(data["resetButton"])}</button></div>
<ul class="wh-collection-grid" data-columns="{columns}">{"".join(cards)}</ul>
<nav class="wh-pagination" aria-label="{e(data["pageNavLabel"])}" data-collection-pages hidden></nav></section>'''


def faq(data):
    """原生 details 保留键盘、无脚本和读屏语义，不渲染任意 HTML。"""
    level = data.get("headingLevel", 2)
    if level not in (2, 3):
        raise ValueError("FAQ headingLevel must be 2 or 3")
    rows = []
    for x in data["items"]:
        links = "".join(link(a["label"], a["href"]) for a in x.get("links", []))
        rows.append(f'<details><summary>{e(x["question"])}</summary><div class="wh-stack"><p>{e(x["answer"])}</p><div class="wh-actions">{links}</div></div></details>')
    return f'<section class="wh-faq wh-stack"><h{level}>{e(data["title"])}</h{level}>{"".join(rows)}</section>'

def downloads(data):
    """平台优先；安装、历史、帮助与许可是独立次级区块，不省略整页责任。"""
    cards = []
    for x in data["platforms"]:
        actions = "".join(link(a["label"], a["href"], "wh-action") for a in x["actions"])
        cards.append(f'''<article class="wh-download-card">
<h3>{e(x["title"])}</h3><p>{e(x["requirement"])}</p>
<p class="wh-muted">{e(x["version"])} · {e(x["date"])}</p>
<div class="wh-actions">{actions}</div><details><summary>{e(x["detailsLabel"])}</summary>
<p>{e(x["fileInfo"])}</p><p>{e(x["installation"])}</p></details></article>''')
    extra = ""
    if data.get("installation"):
        x = data["installation"]
        extra += f'<section class="wh-prose"><h3>{e(x["title"])}</h3><ol>' + "".join(f'<li>{e(v)}</li>' for v in x["steps"]) + "</ol></section>"
    if data.get("resources"):
        extra += '<div class="wh-actions">' + "".join(link(a["label"], a["href"]) for a in data["resources"]) + "</div>"
    if data.get("history"):
        extra += f'<section class="wh-stack"><h3>{e(data["historyTitle"])}</h3>'
        for x in data["history"]:
            actions = "".join(link(a["label"], a["href"]) for a in x["links"])
            extra += f'<details class="wh-release"><summary>{e(x["version"])} · <time datetime="{e(x["date"])}">{e(x["date"])}</time></summary><div class="wh-stack"><p>{e(x["summary"])}</p><div class="wh-actions">{actions}</div></div></details>'
        extra += "</section>"
    if data.get("licenseNote"):
        extra += '<p class="wh-prose">' + e(data["licenseNote"]) + "</p>"
    return f'<section class="wh-stack" aria-label="{e(data["label"])}"><div class="wh-downloads">{"".join(cards)}</div>{extra}</section>'

def pricing(data):
    """周期价是显式数据，支持单一免费方案；对比列必须与方案数吻合。"""
    periods = data.get("periods", [])
    keys = [p["id"] for p in periods]
    if periods and (len(keys) < 2 or len(set(keys)) != len(keys) or data.get("defaultPeriod") not in keys):
        raise ValueError("invalid pricing periods/defaultPeriod")
    if periods and any(sorted(p["period"] for p in plan["prices"]) != sorted(keys) for plan in data["plans"]):
        raise ValueError("each plan must cover every pricing period exactly once")
    controls = ""
    if periods:
        radios = "".join(f'<label><input type="radio" name="{e(data["id"])}-period" value="{e(p["id"])}" data-label="{e(p["label"])}"' + (' checked' if p["id"] == data["defaultPeriod"] else '') + f'> {e(p["label"])}</label>' for p in periods)
        controls = f'<fieldset class="wh-billing" data-pricing-periods hidden><legend>{e(data["periodsLabel"])}</legend>{radios}</fieldset><p role="status" data-pricing-status hidden></p>'
    cards = []
    for x in data["plans"]:
        features = "".join(f"<li>{e(v)}</li>" for v in x["features"])
        if periods:
            amounts = "".join(f'<div data-plan-price="{e(p["period"])}"><p><span class="wh-plan__price">{e(p["amount"])}</span> {e(p["unit"])}</p><p class="wh-muted">{e(p["note"])}</p></div>' for p in x["prices"])
        else:
            amounts = f'<p><span class="wh-plan__price">{e(x["price"])}</span> {e(x["period"])}</p>'
        cards.append(f'<article class="wh-plan" data-pricing-plan><h3>{e(x["name"])}</h3><p>{e(x["description"])}</p>{amounts}<ul>{features}</ul>{link(x["actionLabel"], x["href"], "wh-action")}</article>')
    extra = ""
    comparison = data.get("comparison")
    if comparison:
        head = "".join(f'<th scope="col">{e(x["name"])}</th>' for x in data["plans"])
        rows = []
        for x in comparison["rows"]:
            if len(x["values"]) != len(data["plans"]):
                raise ValueError("comparison cells must match plan count")
            rows.append(f'<tr><th scope="row">{e(x["label"])}</th>' + "".join(f"<td>{e(v)}</td>" for v in x["values"]) + "</tr>")
        extra += f'<div class="wh-comparison" tabindex="0" role="region" aria-label="{e(comparison["title"])}"><table><caption>{e(comparison["title"])}</caption><thead><tr><th scope="col">{e(comparison["featureLabel"])}</th>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    if data.get("faq"):
        extra += faq(data["faq"])
    note = '<p class="wh-prose">' + e(data["billingNote"]) + "</p>" if data.get("billingNote") else ""
    return f'<section class="wh-stack" data-wh-pricing aria-label="{e(data["label"])}" data-period-status="{e(data.get("periodStatus", "{label}"))}">{note}{controls}<div class="wh-pricing">{"".join(cards)}</div>{extra}</section>'
