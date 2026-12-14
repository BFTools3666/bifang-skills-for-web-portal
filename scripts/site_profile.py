"""区分基础项目与已配置站点，统一五类站点、两种建站方式和语言约束。"""

from __future__ import annotations

import re


# 插入顺序就是展示顺序；每类当前仅提供一个内容基础模板。
SITE_TEMPLATES = {
    "marketing": ("营销型网站", "marketing-standard", "multi-page"),
    "corporate": ("企业官网", "corporate-standard", "multi-page"),
    "product": ("产品网站", "product-standard", "multi-page"),
    "blog": ("博客站", "blog-standard", "multi-page"),
    "landing": ("营销单页", "landing-standard", "single-page"),
}
METHODS = ("hugo", "plain-static")


def normalize_language(value: object) -> str:
    """规范化常用语言、文字及地区标签；不冒充完整 BCP 47 注册表验证。"""
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z]{2,3}(?:-[A-Za-z]{4})?(?:-(?:[A-Za-z]{2}|[0-9]{3}))?", value
    ):
        raise ValueError("language must use a supported tag such as en, zh-CN or zh-Hant-TW")
    parts = value.split("-")
    return "-".join([parts[0].lower(), *(p.title() if len(p) == 4 else p.upper() for p in parts[1:])])


def normalize_profile(value: object) -> dict:
    """允许草稿保留未选项，已配置状态必须满足技术、模板和语言的完整约束。"""
    if not isinstance(value, dict):
        raise ValueError("site profile must be a JSON object")
    allowed = {"schemaVersion", "status", "siteType", "templateId", "pageStructure", "method",
               "defaultLanguage", "multilingual", "languages", "urlStrategy", "translationWorkflow"}
    if set(value) - allowed:
        raise ValueError("unknown site profile fields: " + ", ".join(sorted(set(value) - allowed)))
    if type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 3:
        raise ValueError("site profile schemaVersion 3 required; migrate old choices explicitly")
    status = value.get("status")
    if status not in ("draft", "configured"):
        raise ValueError("status must be draft or configured")
    configured = status == "configured"
    site_type = value.get("siteType", "marketing")
    if not isinstance(site_type, str) or site_type not in SITE_TEMPLATES:
        raise ValueError("siteType must be marketing, corporate, product, blog or landing")
    _, default_template, default_structure = SITE_TEMPLATES[site_type]
    template = value.get("templateId")
    structure = value.get("pageStructure")
    if configured:
        template = default_template if template is None else template
        structure = default_structure if structure is None else structure
        if template != default_template:
            raise ValueError("templateId does not belong to siteType")
    elif template is not None:
        raise ValueError("choose the content template in the downstream configured stage")
    if structure not in (None, "single-page", "multi-page"):
        raise ValueError("pageStructure must be single-page or multi-page when chosen")
    if site_type == "landing" and structure not in (None, "single-page"):
        raise ValueError("landing is a single marketing page; choose another type for multiple marketing pages")
    method = value.get("method")
    if method not in METHODS and (configured or method is not None):
        raise ValueError("method must be hugo or plain-static; draft may leave it null")
    raw_language = value.get("defaultLanguage")
    default = normalize_language(raw_language) if raw_language is not None else None
    if configured and default is None:
        raise ValueError("configured profile requires defaultLanguage")
    multi = value.get("multilingual")
    if type(multi) is not bool and (configured or multi is not None):
        raise ValueError("multilingual must be a boolean; draft may leave it null")
    languages = value.get("languages")
    if languages is None:
        languages = [default] if default is not None and multi is False else []
    if not isinstance(languages, list):
        raise ValueError("languages must be a list")
    if not languages and default is not None and multi is False:
        languages = [default]
    languages = [normalize_language(language) for language in languages]
    if len(languages) != len(set(languages)):
        raise ValueError("languages must not contain duplicates")
    if default is not None and languages and default not in languages:
        raise ValueError("defaultLanguage must be included in languages")
    if multi is False and len(languages) > 1:
        raise ValueError("multilingual does not match language count")
    if configured and ((multi and len(languages) < 2) or (not multi and languages != [default])):
        raise ValueError("multilingual does not match language count")
    strategy = value.get("urlStrategy")
    workflow = value.get("translationWorkflow")
    if multi is False:
        strategy = "single" if strategy is None else strategy
        workflow = "not-applicable" if workflow is None else workflow
        valid_strategies, valid_workflows = ("single",), ("not-applicable",)
    elif multi is True:
        valid_strategies = ("prefix-all", "prefix-secondary")
        valid_workflows = ("manual", "ai-assisted-reviewed")
    else:
        valid_strategies, valid_workflows = (), ()
    if strategy not in valid_strategies and (configured or strategy is not None):
        raise ValueError("urlStrategy must match the selected language mode")
    if workflow not in valid_workflows and (configured or workflow is not None):
        raise ValueError("translationWorkflow must match the selected language mode")
    return {"schemaVersion": 3, "status": status, "siteType": site_type,
            "templateId": template, "pageStructure": structure, "method": method,
            "defaultLanguage": default, "multilingual": multi, "languages": languages,
            "urlStrategy": strategy, "translationWorkflow": workflow}


def initial_profile() -> dict:
    """仅默认营销型网站，其余未选配置保持空值而不是伪造用户选择。"""
    return normalize_profile({"schemaVersion": 3, "status": "draft"})
