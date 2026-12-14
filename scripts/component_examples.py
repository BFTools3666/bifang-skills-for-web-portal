"""维护可运行组件参考；只返回文件计划，命令行默认检查，不修改具体网站。"""
from pathlib import Path
from html import escape
import argparse
import json

from component_markup import navigation, collection, downloads, pricing, faq, e
from harness_files import ensure_plain_path

ROOT = Path(__file__).resolve().parents[1]


def sample_data(language):
    """两个语言复用已有短样本；品牌、费用和版本仅是工程参考。"""
    en = language == "en"
    prefix = "en-" if en else ""
    index = prefix + "index.html"
    other = "" if en else "en-"
    t = lambda zh, eng: eng if en else zh
    raw = json.loads((ROOT / "assets/demo" / f"content.{language}.json").read_text(encoding="utf-8"))
    items = []
    for item in raw["collections"]["articles"]["items"]:
        items.append({**item, "href": prefix + item["slug"] + ".html",
            "image": "../../assets/demo/shared-cover.svg", "alt": item["coverAlt"], "date": item["publishedAt"]})
    nav = {"id": "primary", "title": t("组件参考", "Component library"), "home": index,
        "label": t("主导航", "Main navigation"), "openMenu": t("打开菜单", "Open menu"),
        "closeMenu": t("关闭菜单", "Close menu"),
        "links": [{"label": t("文章", "Articles"), "href": index + "#articles"},
                  {"label": t("方案", "Plans"), "href": index + "#pricing"}],
        "cta": {"label": t("下载", "Download"), "href": index + "#downloads"},
        "languageCode": "EN" if en else "ZH",
        "languageLabel": t("选择语言，当前为简体中文", "Choose language, current language English"),
        "languages": [{"label": "简体中文", "lang": "zh-CN", "href": "index.html", "current": not en},
                      {"label": "English", "lang": "en", "href": "en-index.html", "current": en}]}
    listing = {"id": "articles", "title": t("博客", "Blog"), "mode": "compact", "pageSize": 12,
        "columns": 3, "items": items, "summaryLabel": t("第 {from}–{to} 篇，共 {total} 篇", "{from}–{to} of {total} articles"),
        "pageLabel": t("第 {page} 页", "Page {page}"), "pageNavLabel": t("文章分页", "Article pages"),
        "searchLabel": t("搜索文章", "Search articles"), "categoryLabel": t("分类", "Category"),
        "tagLabel": t("标签", "Tag"), "allLabel": t("全部", "All"), "searchButton": t("搜索", "Search"),
        "resetButton": t("清除筛选", "Clear filters"), "noContentLabel": t("还没有文章，欢迎稍后再来。", "No articles yet. Check back soon."), "emptyLabel": t("没有找到匹配文章，试试其他关键词。", "No matching articles. Try another search.")}
    download = {"label": t("选择下载平台", "Choose a platform"), "platforms": []}
    for platform, requirement, architectures in [
        ("Windows", "Windows 10 / 11", ["x64"]),
        ("macOS", "macOS 13+", ["Apple silicon", "Intel"])
    ]:
        download["platforms"].append({"title": platform, "requirement": requirement, "version": "1.0.0",
            "date": "2026-01-24", "detailsLabel": t("系统要求与安装说明", "Requirements and installation"),
            "fileInfo": t("标准安装版 · 安装空间约 120 MB", "Standard installer · About 120 MB of disk space"),
            "installation": t("关闭旧版本后安装，完成后从应用列表打开。", "Close the previous version, install, then open from your applications."),
            "actions": [{"label": t("下载 " + arch + " 版", "Download for " + arch),
                "href": prefix + ("windows" if platform == "Windows" else "mac-" + ("arm" if arch == "Apple silicon" else "intel")) + ".html"} for arch in architectures]})
    plans = {"label": t("选择适合的方案", "Choose your plan"), "plans": []}
    for name, price, desc, features in [
        (t("入门", "Starter"), "¥0", t("从个人使用开始", "Start with personal use"),
         [t("个人工作空间", "Personal workspace"), t("基础内容整理", "Essential content tools")]),
        ("Plus", "¥49", t("适合持续使用", "For regular use"),
         [t("五个工作空间", "Five workspaces"), t("自定义分类", "Custom categories"), t("内容导出", "Content export")]),
        ("Team", "¥149", t("适合小团队协作", "For small teams"),
         [t("共享工作空间", "Shared workspaces"), t("成员权限管理", "Member permissions"), t("优先支持", "Priority support")])]:
        plans["plans"].append({"name": name, "price": price, "period": t("/ 月", "/ month"), "description": desc,
            "features": features, "href": index + "#downloads", "actionLabel": t("开始使用", "Get started")})
    plans.update(id="plans", periodsLabel=t("计费周期", "Billing period"), defaultPeriod="month",
        periodStatus=t("当前选择：{label}", "Selected: {label}"),
        periods=[{"id":"month","label":t("月付","Monthly")},{"id":"year","label":t("年付","Yearly")}],
        billingNote=t("价格以人民币计。按年支付的套餐显示折合月价和全年总额。", "Prices are in CNY. Annual plans show the monthly equivalent and yearly total."),
        comparison={"title":t("比较方案权益","Compare features"),"featureLabel":t("权益","Feature"),"rows":[
            {"label":t("工作空间","Workspaces"),"values":["1","5",t("团队共享","Shared with team")]},
            {"label":t("内容导出","Content export"),"values":[t("基础格式","Basic formats"),t("多种格式","Multiple formats"),t("多种格式","Multiple formats")]},
            {"label":t("支持方式","Support"),"values":[t("帮助中心","Help center"),t("邮件支持","Email support"),t("优先支持","Priority support")]}]},
        faq={"title":t("方案常见问题","Plan questions"),"headingLevel":3,"items":[
            {"question":t("可以先使用免费方案吗？","Can I start with the free plan?"),"answer":t("可以，入门方案提供一个个人工作空间，适合先熟悉基础功能。","Yes. Starter provides one personal workspace for exploring the core features.")},
            {"question":t("年付价格如何计算？","How does annual billing work?"),"answer":t("年付方案一次支付全年费用，套餐卡同时列出折合月价和全年总额。","Annual plans are paid once per year. Each card shows the monthly equivalent and total annual charge.")},
            {"question":t("如何选择合适的方案？","Which plan should I choose?"),"answer":t("个人初次使用可从入门开始；需要更多工作空间可选 Plus；多人共用时查看 Team 的权限与协作权益。","Start with Starter for personal use, choose Plus for more workspaces, or compare Team for shared work and permissions.")}]})
    for plan, monthly, annual in zip(plans["plans"], (0,49,149), (0,39,119)):
        plan["prices"]=[{"period":"month","amount":f"¥{monthly}","unit":t("/ 月","/ month"),"note":t("长期免费" if monthly==0 else "每月支付", "Free to use" if monthly==0 else "Billed monthly")},
            {"period":"year","amount":f"¥{annual}","unit":t("/ 月","/ month"),"note":t("长期免费" if annual==0 else f"按年支付 ¥{annual*12}", "Free to use" if annual==0 else f"Billed yearly at ¥{annual*12}")}]
    download.update(
        installation={"title":t("安装与开始使用","Install and get started"),"steps":[
            t("选择与你设备和处理器相符的版本。","Choose the version for your device and processor."),
            t("打开安装程序，并按提示完成安装。","Open the installer and follow its instructions."),
            t("启动应用，按首次使用指引创建工作空间。","Open the application and follow the first-use guide.")]},
        resources=[{"label":t("首次使用帮助","Getting started"),"href":prefix+"first-visit-checklist.html"},
                   {"label":t("了解版本更新","Read about updates"),"href":prefix+"read-updates.html"}],
        historyTitle=t("历史版本与说明","Release history"),
        history=[{"version":v,"date":d,"summary":t(zh,eng),"links":[{"label":t("查看版本说明","Read release notes"),"href":prefix+"release-"+v.replace(".","-")+".html"}]} for v,d,zh,eng in [
            ("1.0.0","2026-01-24","整理首次使用引导与分类入口。","Refined first-use guidance and category navigation."),
            ("0.9.0","2026-01-10","增加内容整理和导出入口。","Added content organization and export entry points."),
            ("0.8.0","2025-12-20","提供基础工作空间与阅读功能。","Introduced basic workspaces and reading features.")]],
        licenseNote=t("使用前请阅读所选版本的许可说明，并保留自己的内容备份。","Read the license supplied with your chosen version and keep a backup of your content."))

    return nav, listing, download, plans


def document(language, title, nav, body, scripts=False):
    """完整静态参考页与稳定相对资源，无外链依赖。"""
    js = '<script defer src="../../assets/components/pricing.js"></script><script defer src="../../assets/components/collection-state.js"></script><script defer src="../../assets/components/content-list.js"></script>' if scripts else ""
    skip = "Skip to content" if language == "en" else "跳到正文"
    return f'''<!doctype html><html lang="{language}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{e(title)}</title>
<link rel="stylesheet" href="../../assets/website-base/responsive.css">
<link rel="stylesheet" href="../../assets/components/components.css">
<script defer src="../../assets/website-base/interactions.js"></script>{js}</head><body>
<a class="wh-skip" href="#main-content">{skip}</a>{navigation(nav)}
<main class="wh-container wh-section wh-stack" id="main-content" tabindex="-1">{body}</main></body></html>
'''


def paragraph_body(markdown):
    """只支持内置样本使用的标题、段落与列表；全部转义，不用 unsafe HTML。"""
    parts = []
    for block in markdown.split("\n\n"):
        if block.startswith("## "):
            parts.append("<h2>" + e(block[3:]) + "</h2>")
        elif block.startswith("- "):
            parts.append("<ul>" + "".join("<li>" + e(line[2:]) + "</li>" for line in block.splitlines()) + "</ul>")
        else:
            parts.append("<p>" + e(block) + "</p>")
    return "".join(parts)


def preview_files():
    """确定性生成静态参考、可复制片段和输入数据，不把资料加入真实站点。"""
    result = {}
    for language in ("zh-CN", "en"):
        en = language == "en"
        prefix = "en-" if en else ""
        nav, listing, download, plans = sample_data(language)
        note = ("Engineering reference: copy the selected component and adapt its data and brand. Sample plans and platforms are fictional."
                if en else "工程组件参考：只迁移需要的组件并适配内容与品牌。此处套餐和平台资料为模拟样本。")
        title = "Component library" if en else "组件参考"
        body = f'<h1>{title}</h1><p class="wh-prose">{note}</p><div id="articles" class="wh-section">{collection(listing)}</div>'
        body += f'<div id="pricing" class="wh-section wh-stack"><h2>{"Plans" if en else "方案与权益"}</h2>{pricing(plans)}</div>'
        body += f'<div id="downloads" class="wh-section wh-stack"><h2>{"Download" if en else "选择平台，开始使用"}</h2>{downloads(download)}</div>'
        result[f"examples/components/{prefix}index.html"] = document(language, title, nav, body, True)
        result[f"examples/components/data.{language}.json"] = json.dumps(
            {"navigation": nav, "collection": listing, "downloads": download, "pricing": plans}, ensure_ascii=False, indent=2) + "\n"
        for item in listing["items"]:
            page_nav = {**nav, "languages": [
                {**x, "href": ("" if x["lang"] == "zh-CN" else "en-") + item["slug"] + ".html"} for x in nav["languages"]]}
            back = "Back to articles" if en else "返回文章列表"
            body = f'<article class="wh-prose"><a href="{prefix}index.html#articles">{back}</a><h1>{e(item["title"])}</h1><p>{e(item["author"])} · <time datetime="{item["date"]}">{item["date"]}</time></p>'
            body += f'<img src="{item["image"]}" width="960" height="540" alt="{e(item["alt"])}">'
            body += paragraph_body(item["body"]) + "</article>"
            result[f'examples/components/{prefix}{item["slug"]}.html'] = document(language, item["title"], page_nav, body)
        for slug, platform in [("windows", "Windows x64"), ("mac-arm", "macOS Apple silicon"), ("mac-intel", "macOS Intel")]:
            page_nav = {**nav, "languages": [
                {**x, "href": ("" if x["lang"] == "zh-CN" else "en-") + slug + ".html"} for x in nav["languages"]]}
            title = platform + (" installation" if en else " 安装指南")
            steps = ["Open the installer", "Follow the installation steps", "Open the application"] if en else ["打开安装程序", "按提示完成安装", "从应用列表打开"]
            body = f'<article class="wh-prose"><h1>{title}</h1><p>{"Version" if en else "版本"} 1.0.0 · {platform}</p><ol>'
            body += "".join("<li>" + e(step) + "</li>" for step in steps) + "</ol>"
            body += f'<p><a href="{prefix}index.html#downloads">{"Choose another platform" if en else "选择其他平台"}</a></p></article>'
            result[f"examples/components/{prefix}{slug}.html"] = document(language, title, page_nav, body)
        for release in download["history"]:
            release_nav = {**nav, "languages":[{**x,"href":("" if x["lang"]=="zh-CN" else "en-")+"release-"+release["version"].replace(".","-")+".html"} for x in nav["languages"]]}
            title = ("Release " if en else "版本 ") + release["version"]
            release_body = f'<article class="wh-prose"><h1>{e(title)}</h1><time datetime="{release["date"]}">{release["date"]}</time><p>{e(release["summary"])}</p><p>{e("Keep a backup before updating and review the current platform requirements." if en else "升级前保留内容备份，并核对当前平台的运行要求。")}</p><a href="{prefix}index.html#downloads">{e("Back to downloads" if en else "返回下载")}</a></article>'
            result[f'examples/components/{prefix}release-{release["version"].replace(".","-")}.html'] = document(language,title,release_nav,release_body)
        # 一个边界参考复用现有条目；不扩大正式 Demo 集合或生成新图片。
        sections = []
        import copy
        for count in (0,1,2,3):
            subset = copy.deepcopy(listing)
            subset.update(id=f"boundary-{count}",title=f'{count} '+("items" if en else "条内容"),items=subset["items"][:count])
            if count == 3:
                subset["items"][0]["title"] = ("A long title that should wrap naturally without hiding the article or stretching the full page" if en else "较长标题应当自然换行并保留完整阅读入口，不应撑宽页面或通过截断隐藏关键信息")
                subset["items"][1]["image"] = ""
                subset["columns"] = 4
            sections.append(collection(subset))
        boundary_nav={**nav,"languages":[{**x,"href":("" if x["lang"]=="zh-CN" else "en-")+"states.html"} for x in nav["languages"]]}
        result[f"examples/components/{prefix}states.html"] = document(language, "Collection states" if en else "列表边界", boundary_nav, '<h1>'+("Collection states" if en else "列表边界")+'</h1>'+"".join(sections), True)

        if not en:
            for name, markup in [("navigation", navigation(nav)), ("content-list", collection(listing)),
                                 ("downloads", downloads(download)), ("pricing", pricing(plans)), ("faq", faq(plans["faq"]))]:
                result[f"templates/components/plain/{name}.html"] = markup + "\n"
    return result


def main():
    """源维护显式刷新参考资产；下游可复制组件，不需要运行本程序。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if json.loads((ROOT / "harness.json").read_text(encoding="utf-8")).get("kind") != "harness":
        parser.error("reference refresh is source-only")
    planned = preview_files()
    for relative in planned:
        ensure_plain_path(ROOT / relative)
    different = []
    for relative, content in planned.items():
        path = ROOT / relative
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            different.append(relative)
            if args.refresh:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
    print(json.dumps({"changed": different, "refreshed": args.refresh}, ensure_ascii=False))
    return 0 if args.refresh or not different else 1


if __name__ == "__main__":
    raise SystemExit(main())
