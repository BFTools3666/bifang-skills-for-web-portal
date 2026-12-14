"""验证默认营销型、五种类型、两种方式及分阶段配置的真实行为。"""

import copy
import json
from pathlib import Path
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))
from site_profile import SITE_TEMPLATES, initial_profile, normalize_profile


class SiteProfileTests(unittest.TestCase):
    """验证草稿不强迫提前决策，已配置状态不能留缺口或混用模板。"""

    def setUp(self) -> None:
        """构造两种完整配置输入，单语言的非适用项允许派生。"""
        self.single = {"schemaVersion": 3, "status": "configured", "method": "plain-static",
                       "defaultLanguage": "ZH-cn", "multilingual": False}
        self.multi = {"schemaVersion": 3, "status": "configured", "siteType": "product",
                      "method": "hugo", "defaultLanguage": "zh-CN", "multilingual": True,
                      "languages": ["zh-CN", "en"], "urlStrategy": "prefix-all",
                      "translationWorkflow": "manual"}

    def test_default_is_marketing_first_without_other_invented_choices(self) -> None:
        """默认顺序与初始值一致，基础项目不猜测技术、语言和模板。"""
        self.assertEqual(list(SITE_TEMPLATES), ["marketing", "corporate", "product", "blog", "landing"])
        result = initial_profile()
        self.assertEqual(result["siteType"], "marketing")
        self.assertEqual(result["status"], "draft")
        for field in ("method", "defaultLanguage", "multilingual", "templateId", "pageStructure"):
            self.assertIsNone(result[field])
        self.assertEqual(normalize_profile(result), result)

    def test_single_language_and_template_defaults_are_derived(self) -> None:
        """模板随类型派生，语言归一化不改变输入对象。"""
        before = copy.deepcopy(self.single)
        result = normalize_profile(self.single)
        self.assertEqual(result["defaultLanguage"], "zh-CN")
        self.assertEqual(result["languages"], ["zh-CN"])
        self.assertEqual(result["urlStrategy"], "single")
        self.assertEqual(result["templateId"], "marketing-standard")
        self.assertEqual(result["pageStructure"], "multi-page")
        self.assertEqual(self.single, before)

    def test_promoting_draft_derives_single_language_without_duplicate_input(self) -> None:
        """直接补全初始草稿时，不要求重复提供同一个单语言列表。"""
        profile = initial_profile()
        profile.update(self.single)
        result = normalize_profile(profile)
        self.assertEqual(result["languages"], ["zh-CN"])
        self.assertEqual(result["templateId"], "marketing-standard")

    def test_all_five_types_work_with_both_supported_methods(self) -> None:
        """每类内容模板与技术方式独立，模板资产实际存在。"""
        for site_type, (_, template_id, structure) in SITE_TEMPLATES.items():
            for method in ("hugo", "plain-static"):
                with self.subTest(site_type=site_type, method=method):
                    result = normalize_profile(dict(self.single, siteType=site_type, method=method))
                    self.assertEqual(result["templateId"], template_id)
                    self.assertEqual(result["pageStructure"], structure)
                    self.assertTrue((SOURCE / "templates/content-structures" / (template_id + ".md")).is_file())

    def test_removed_methods_and_types_are_rejected(self) -> None:
        """收窄选项后不能通过旧框架、custom 或旧分类旁路配置。"""
        for method in ("astro", "custom", "wordpress", [], ""):
            with self.subTest(method=method), self.assertRaises(ValueError):
                normalize_profile(dict(self.single, method=method))
        for site_type in ("lead-generation", "campaign", "content", "portfolio", "custom", "undecided"):
            with self.subTest(site_type=site_type), self.assertRaises(ValueError):
                normalize_profile(dict(self.single, siteType=site_type))

    def test_draft_keeps_known_partial_choices(self) -> None:
        """用户提前说明的类型、技术和部分语言不会丢失，也不强迫补全。"""
        result = normalize_profile({"schemaVersion": 3, "status": "draft", "siteType": "blog",
                                    "method": "hugo", "defaultLanguage": "en", "multilingual": True,
                                    "languages": ["en"]})
        self.assertEqual(result["siteType"], "blog")
        self.assertEqual(result["languages"], ["en"])
        self.assertIsNone(result["urlStrategy"])
        self.assertIsNone(result["templateId"])

    def test_configured_requires_technical_and_language_choices(self) -> None:
        """进入已配置阶段必须明确技术、默认语言与多语言开关。"""
        for field in ("method", "defaultLanguage", "multilingual"):
            profile = dict(self.single)
            del profile[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                normalize_profile(profile)

    def test_multilingual_requires_complete_conditionals(self) -> None:
        """多语言配置不能省略语言范围、URL 或译文来源。"""
        for field in ("languages", "urlStrategy", "translationWorkflow"):
            profile = dict(self.multi)
            del profile[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                normalize_profile(profile)
        result = normalize_profile(dict(self.multi, urlStrategy="prefix-secondary"))
        self.assertEqual(result["urlStrategy"], "prefix-secondary")

    def test_conflicting_language_count_or_duplicates_are_rejected(self) -> None:
        """关系错误在完整配置中失败，草稿也不能保存已知矛盾。"""
        cases = [dict(self.multi, languages=["en", "fr"]), dict(self.multi, languages=["zh-CN"]),
                 dict(self.multi, languages=["zh-CN", "ZH-cn"]),
                 dict(self.single, languages=["zh-CN", "en"]),
                 dict(self.single, status="draft", languages=["zh-CN", "en"])]
        for profile in cases:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                normalize_profile(profile)

    def test_template_and_landing_structure_are_checked(self) -> None:
        """跨类型模板和多页营销单页不可通过，其他类型可按内容调整结构。"""
        for profile in (dict(self.single, templateId="blog-standard"),
                        dict(self.single, siteType="landing", pageStructure="multi-page"),
                        dict(self.single, status="draft", templateId="marketing-standard")):
            with self.assertRaises(ValueError):
                normalize_profile(profile)
        self.assertEqual(normalize_profile(dict(self.single, siteType="product", pageStructure="single-page"))["pageStructure"], "single-page")

    def test_language_tags_and_invalid_types(self) -> None:
        """支持常用文字与地区标签，拒绝错误类型和未支持的扩展字段。"""
        result = normalize_profile(dict(self.multi, defaultLanguage="zh-hant-tw", languages=["zh-hant-tw", "EN-us"]))
        self.assertEqual(result["languages"], ["zh-Hant-TW", "en-US"])
        cases = [[], dict(self.single, schemaVersion=2), dict(self.single, schemaVersion=True),
                 dict(self.single, multilingual="false"), dict(self.single, methodDetail="hidden"),
                 dict(self.single, defaultLanguage="zh_CN"), dict(self.single, languages="en"),
                 dict(self.single, status="ready"), dict(self.single, translationWorkflow="manual")]
        for profile in cases:
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                normalize_profile(profile)

    def test_examples_are_complete_configurations(self) -> None:
        """分发的配置示例可直接由新站点工具解析且已规范化。"""
        for filename in ("site-profile.single.json", "site-profile.multilingual.json"):
            profile = json.loads((SOURCE / "templates" / filename).read_text(encoding="utf-8"))
            self.assertEqual(normalize_profile(profile), profile)


if __name__ == "__main__":
    unittest.main()
