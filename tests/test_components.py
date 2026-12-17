"""组件数据、真实 HTML、隔离 Hugo 渲染与脚本行为；不宣称替代视觉验收。"""
import json
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from component_examples import preview_files, sample_data
from component_markup import navigation, collection, downloads, pricing, faq, url
from harness_files import required_files
from block_dom import Document


class Markup(HTMLParser):
    """收集可检查结构，保留每个属性的实际解码值。"""
    def __init__(self, text):
        super().__init__()
        self.nodes = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs)))


class ComponentTests(unittest.TestCase):
    def test_reference_is_current_and_in_package(self):
        inventory = set(required_files("harness"))
        for name, text in preview_files().items():
            with self.subTest(name=name):
                self.assertIn(name, inventory)
                self.assertEqual((ROOT / name).read_text(encoding="utf-8"), text)

    def test_reference_links_and_assets_resolve(self):
        for name, text in preview_files().items():
            if not name.endswith(".html") or "/plain/" in name:
                continue
            for tag, attrs in Markup(text).nodes:
                for field in ("href", "src"):
                    if field not in attrs:
                        continue
                    target = urlsplit(attrs[field])
                    self.assertFalse(target.scheme, (name, attrs[field]))
                    dest = (ROOT / name).parent / unquote(target.path) if target.path else ROOT / name
                    self.assertTrue(dest.is_file(), (name, attrs[field]))
                    if target.fragment:
                        ids = {a.get("id") for _, a in Markup(dest.read_text(encoding="utf-8")).nodes}
                        self.assertIn(unquote(target.fragment), ids)

    def test_bilingual_items_and_download_targets(self):
        zh = sample_data("zh-CN")
        en = sample_data("en")
        self.assertEqual([x["id"] for x in zh[1]["items"]], [x["id"] for x in en[1]["items"]])
        self.assertEqual(len(zh[1]["items"]), 13)
        for data in (zh, en):
            links = [a["href"] for p in data[2]["platforms"] for a in p["actions"]]
            self.assertEqual(len(set(links)), 3)
            self.assertTrue(all(x.endswith(".html") for x in links))

    def test_navigation_no_js_and_language_semantics(self):
        nav = sample_data("zh-CN")[0]
        nodes = Markup(navigation(nav)).nodes
        toggle = next(a for _, a in nodes if "data-wh-nav-toggle" in a)
        self.assertIn("hidden", toggle)
        panel = next(a for _, a in nodes if a.get("id") == toggle["aria-controls"])
        self.assertNotIn("hidden", panel)
        self.assertEqual(len([a for t, a in nodes if t == "details"]), 1)
        self.assertEqual(len([a for t, a in nodes if t == "a" and "hreflang" in a]), 2)
        nav["languages"] = nav["languages"][:1]
        self.assertNotIn("data-wh-language", navigation(nav))

    def test_collection_complete_html_and_escaped_content(self):
        data = sample_data("zh-CN")[1]
        data["items"][0]["title"] = '<script>alert("x")</script>'
        data["items"][0]["tags"] = ['a" & 中文']
        text = collection(data)
        self.assertNotIn("<script>", text)
        cards = [a for _, a in Markup(text).nodes if "data-collection-item" in a]
        self.assertEqual(len(cards), 13)
        self.assertEqual(json.loads(cards[0]["data-tags"]), ['a" & 中文'])
        self.assertTrue(all("hidden" not in a for a in cards))

    def assert_collection_mode_and_links(self, markup, data, mode):
        """核对真实HTML的控件和封面所属链接，不以源码字符串存在当行为。"""
        document = Document(markup)
        fields = [a for tag, a in Markup(markup).nodes if tag == "select" and a.get("name") in {"category", "tag"}]
        self.assertEqual(len(fields), 2 if mode == "complete" else 0)
        self.assertEqual(len([a for tag, a in Markup(markup).nodes if tag == "input" and a.get("name") == "q"]), 1)
        cards = [n for n in document.root.nodes() if "data-collection-item" in n.attrs]
        self.assertEqual(len(cards), len(data["items"]))
        for card, item in zip(cards, data["items"]):
            anchors = [n for n in card.nodes() if n.tag == "a"]
            cover = next(n for n in anchors if "wh-collection-cover" in n.attrs.get("class", "").split())
            self.assertTrue(any(n.tag == "img" for n in cover.nodes()))
            self.assertEqual(cover.attrs["href"], item["href"])
            title = next(n for n in anchors if n is not cover and n.text() == item["title"])
            self.assertEqual(title.attrs["href"], cover.attrs["href"])
            self.assertEqual(cover.attrs["aria-label"], item["title"])

    def test_compact_search_only_and_complete_filters_keep_cover_links(self):
        for language in ("zh-CN", "en"):
            for mode in ("compact", "complete"):
                data = sample_data(language)[1]
                data["mode"] = mode
                with self.subTest(language=language, mode=mode):
                    self.assert_collection_mode_and_links(collection(data), data, mode)
            data.pop("mode")
            self.assert_collection_mode_and_links(collection(data), data, "compact")
        data["mode"] = "unsupported"
        with self.assertRaises(ValueError):
            collection(data)

    def test_urls_reject_script_and_protocol_relative(self):
        for bad in ("javascript:alert(1)", "data:text/html,x", "//evil.test/", "\\evil", "java\nscript:x", " /safe", "/safe ", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                url(bad)
        self.assertEqual(url("../files/app.zip"), "../files/app.zip")

    def test_known_single_free_plan_is_not_expanded(self):
        data = sample_data("zh-CN")[3]
        data["plans"] = data["plans"][:1]
        data.pop("periods")
        data.pop("comparison")
        data.pop("faq")
        markup = Markup(pricing(data))
        self.assertEqual(len([a for t, a in markup.nodes if t == "article"]), 1)

    def test_pricing_complete_without_js_and_rejects_mismatched_data(self):
        data = sample_data("zh-CN")[3]
        nodes = Markup(pricing(data)).nodes
        prices = [a for _, a in nodes if "data-plan-price" in a]
        self.assertEqual(len(prices), 6)
        self.assertTrue(all("hidden" not in a for a in prices))
        self.assertEqual(len([a for t, a in nodes if t == "th" and a.get("scope") == "row"]), 3)
        data["plans"][0]["prices"].pop()
        with self.assertRaises(ValueError):
            pricing(data)
        data = sample_data("en")[3]
        data["comparison"]["rows"][0]["values"].pop()
        with self.assertRaises(ValueError):
            pricing(data)

    def test_faq_is_native_and_escapes_input(self):
        data = {"title": "Questions", "items": [{"question": "<img src=x>", "answer": "<script>x</script>"}]}
        text = faq(data)
        nodes = Markup(text).nodes
        self.assertEqual(len([1 for t, _ in nodes if t == "details"]), 1)
        self.assertEqual(len([1 for t, _ in nodes if t == "summary"]), 1)
        self.assertNotIn("<script>", text)
        self.assertNotIn("<img", text)
        data["headingLevel"] = "2 onclick=x"
        with self.assertRaises(ValueError):
            faq(data)

    def test_download_installation_and_release_history_targets(self):
        data = sample_data("en")[2]
        text = downloads(data)
        self.assertIn("<ol>", text)
        self.assertEqual(len([a for t, a in Markup(text).nodes if a.get("class") == "wh-release"]), 3)
        pages = preview_files()
        for item in data["history"]:
            dest = "examples/components/" + item["links"][0]["href"]
            self.assertIn(item["version"], pages[dest])
            self.assertIn(item["date"], pages[dest])
            self.assertIn(item["summary"], pages[dest])

    def test_empty_collection_visible_without_javascript(self):
        data = sample_data("en")[1]
        data["items"] = []
        nodes = Markup(collection(data)).nodes
        empty = next(a for _, a in nodes if "data-collection-empty" in a)
        self.assertNotIn("hidden", empty)
        self.assertIn(data["noContentLabel"], collection(data))

    def test_node_collection_behavior(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node unavailable; component model checks not run")
        result = subprocess.run([node, "--test", str(ROOT / "tests/components.test.cjs")],
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_hugo_partials_render_actual_html(self):
        hugo = shutil.which("hugo")
        if not hugo:
            self.skipTest("Hugo unavailable; partial build not run")
        with tempfile.TemporaryDirectory(prefix="harness-components-") as tmp:
            project = Path(tmp)
            (project / "hugo.toml").write_text('baseURL = "https://example.invalid/"\ndisableKinds = ["taxonomy", "term", "rss", "sitemap"]\n', encoding="utf-8")
            (project / "layouts/partials/components").mkdir(parents=True)
            for source in (ROOT / "templates/components/hugo").glob("*.html"):
                shutil.copyfile(source, project / "layouts/partials/components" / source.name)
            (project / "data").mkdir()
            (project / "content").mkdir()
            (project / "content/_index.md").write_text('---\ntitle: Components\n---\n', encoding="utf-8")
            (project / "layouts/index.html").write_text(
                '{{ $data := dict }}{{ if ge hugo.Version "0.156.0" }}{{ $data = hugo.Data }}'
                '{{ else }}{{ $data = site.Data }}{{ end }}'
                '{{ partial "components/navigation.html" $data.component.navigation }}'
                '{{ partial "components/content-list.html" $data.component.collection }}'
                '{{ partial "components/downloads.html" $data.component.downloads }}'
                '{{ partial "components/pricing.html" $data.component.pricing }}', encoding="utf-8")
            for lang, mode in (("zh-CN", "compact"), ("en", "compact"), ("zh-CN", "complete"), ("en", "complete")):
                data = dict(zip(("navigation", "collection", "downloads", "pricing"), sample_data(lang)))
                data["collection"]["mode"] = mode
                (project / "data/component.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                result = subprocess.run([hugo, "--source", str(project)], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                text = (project / "public/index.html").read_text(encoding="utf-8")
                self.assert_collection_mode_and_links(text, data["collection"], mode)
                nodes = Markup(text).nodes
                cards = [a for _, a in nodes if "data-collection-item" in a]
                self.assertEqual(len(cards), 13)
                self.assertEqual(json.loads(cards[0]["data-tags"]), data["collection"]["items"][0]["tags"])
                images = [a for t, a in nodes if t == "img"]
                self.assertEqual(images[0]["alt"], data["collection"]["items"][0]["alt"])
                self.assertNotIn("ZgotmplZ", text)
                self.assertEqual(len([a for _, a in nodes if "data-plan-price" in a]), 6)
                self.assertEqual(len([a for t, a in nodes if a.get("class") == "wh-release"]), 3)
                self.assertEqual(len([a for t, a in nodes if t == "th" and a.get("scope") == "row"]), 3)
                self.assertIn(data["pricing"]["faq"]["items"][0]["answer"], text)


if __name__ == "__main__":
    unittest.main()
