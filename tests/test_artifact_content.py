"""真实文件中的施工文案/占位扫描；与正常业务词和教程正文区分。"""

import json
from pathlib import Path
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from artifact_content import _artifact_placeholder_errors, _placeholder_issue


class ArtifactContentTests(unittest.TestCase):
    """只证明已识别的静态泄漏模式，不证明营销文案或栏目内容已经合格。"""

    def setUp(self) -> None:
        sandbox = tempfile.TemporaryDirectory(prefix="artifact-copy-test-")
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name).resolve()

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_rejects_reserved_contact_domains_and_html_entities(self) -> None:
        for address in ("hello@bifang.invalid", "contact@brand.test", "sales@sub.brand.example",
                        "support&#64;bifang&#46;invalid"):
            with self.subTest(address=address):
                path = self.write("index.html", f'<a href="mailto:{address}">{address}</a>')
                self.assertEqual(_placeholder_issue(path), "placeholder email")

    def test_rejects_internal_notes_in_visible_copy_attributes_and_comments(self) -> None:
        cases = (
            "<p>本地设计预览 · 内容草稿，下载文件尚未接入</p>",
            "<p>本地<span>设计</span>预览</p>",
            '<div aria-label="公开联系方式尚未提供"></div>',
            '<img alt="当前资料明确了上述能力" src="/diagram.svg">',
            "<p>本站不把这些未知信息写成已验证承诺。</p>",
            "<!-- 本地设计预览 -->",
            "<footer>Local preview / Not published</footer>",
            "<p>This article is a website preview draft.</p>",
        )
        for case in cases:
            with self.subTest(case=case):
                self.assertEqual(_placeholder_issue(self.write("index.html", case)),
                                 "internal production note")

    def test_rejects_decoded_frontend_json_and_inline_json(self) -> None:
        payload = json.dumps({"copy": {"footer": "公开联系方式尚未提供"}}, ensure_ascii=True)
        for name, text in (
            ("assets/copy.json", payload),
            ("index.html", '<script type="application/json">' + payload + "</script>"),
            ("assets/copy.js", "window.copy = " + payload + ";"),
        ):
            with self.subTest(name=name):
                self.assertEqual(_placeholder_issue(self.write(name, text)),
                                 "internal production note")
        contact = json.dumps({"email": "hello@bifang.invalid"}).replace("@", r"\u0040")
        self.assertEqual(_placeholder_issue(self.write("assets/contact.json", contact)),
                         "placeholder email")

    def test_rejects_published_draft_badges_without_banning_the_word(self) -> None:
        for content in ('<article><span class="pill">草稿</span></article>',
                        '<span class="badge"><b>Draft</b></span>',
                        '<aside class="draft-note">内容草稿</aside>'):
            with self.subTest(content=content):
                self.assertEqual(_placeholder_issue(self.write("index.html", content)),
                                 "draft publication badge")

    def test_accepts_product_states_editorial_terms_and_honest_facts(self) -> None:
        cases = {
            "tutorial.html": "<article><h1>如何保存草稿</h1><p>订单待确认时可以取消。"
                             "发布前先保存为草稿，再邀请编辑审核。</p>"
                             "<pre><code>&lt;span class='pill'&gt;草稿&lt;/span&gt;"
                             "本地设计预览</code></pre></article>",
            "pricing.html": "<h1>免费使用</h1><p>目前不收费，无需信用卡。</p>",
            "search.html": "<p>没有符合当前筛选条件的文章。</p><button>清除筛选</button>",
            "downloads.html": "<p>此版本不支持 Windows 7。请选择受支持的系统。</p>",
            "copy.json": json.dumps({"draft": "Draft", "title": "了解草稿功能",
                                    "status": "订单待确认"}, ensure_ascii=True),
            "features.html": '<h2>预约产品演示</h2><p>联系 hello@examplelabs.com。</p>',
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                self.assertIsNone(_placeholder_issue(self.write(name, content)))

    def test_only_scans_artifact_tree_and_reports_relative_path(self) -> None:
        output = self.root / "public"
        output.mkdir()
        self.write("docs/site/content.md", "公开联系方式尚未提供")
        self.write("public/index.html", "<h1>产品与服务</h1>")
        self.write("public/assets/copy.json", '{"footer":"公开联系方式尚未提供"}')
        errors = _artifact_placeholder_errors(output)
        self.assertEqual(errors, ["website artifact contains internal production note: assets/copy.json"])

    def test_binary_assets_are_not_decoded_as_copy(self) -> None:
        path = self.root / "image.bin"
        path.write_bytes(b"\0" + "本地设计预览".encode("utf-8"))
        self.assertIsNone(_placeholder_issue(path))


if __name__ == "__main__":
    unittest.main()
