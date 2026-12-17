"""预制内容与快速取用回归，确认不扩量、不联网、不覆盖和语言对应。"""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))
from prepare_demo_content import prepare


class DemoContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / ".harness").mkdir()
        (self.root / "harness.json").write_text('{"kind":"project"}', encoding="utf-8")
        self.profile = self.root / ".harness/site-profile.json"
        self.profile.write_text('{"status":"configured","languages":["zh-CN","en"]}', encoding="utf-8")
        shutil.copytree(SOURCE / "assets/demo", self.root / "assets/demo")

    def test_bundled_volume_shared_image_and_language_alignment(self):
        ids = []
        for language in ("zh-CN", "en"):
            data = json.loads((self.root / f"assets/demo/content.{language}.json").read_bytes())
            c = data["collections"]
            self.assertEqual(len(c["articles"]["items"]), 13)
            self.assertEqual(c["articles"]["pageSize"], 12)
            self.assertEqual([len(c["articles"]["items"][i:i+12]) for i in range(0, 13, 12)], [12, 1])
            self.assertEqual(len(c["help-center"]["items"]), 6)
            self.assertEqual(len(c["changelog"]["items"]), 3)
            items = c["articles"]["items"]
            self.assertEqual(len({x["id"] for x in items}), 13)
            self.assertEqual({x["cover"] for x in items}, {"shared-cover.svg"})
            self.assertTrue(all(x["body"] and x["summary"] and x["author"] and x["publishedAt"] for x in items))
            ids.append({name: [x["id"] for x in value["items"]] for name, value in c.items()})
        self.assertEqual(ids[0], ids[1])
        svg = ET.parse(self.root / "assets/demo/shared-cover.svg")
        self.assertEqual(svg.getroot().tag, "{http://www.w3.org/2000/svg}svg")
        self.assertFalse(svg.findall(".//{http://www.w3.org/2000/svg}image"))

    def test_exported_changelog_distinguishes_modes_without_rewriting_articles(self):
        prepare(self.root, ["articles", "changelog"], apply=True)
        for language in ("zh-CN", "en"):
            versions = json.loads((self.root / f".harness/demo-content/changelog.{language}.json").read_bytes())
            self.assertNotIn("pageSize", versions)
            self.assertEqual(len(versions["items"]), 3)
            self.assertEqual(versions["presentationByMode"]["compact"], {"pagination": False, "pageSize": None})
            self.assertEqual(versions["presentationByMode"]["complete"], {"pagination": True, "pageSize": 2})
            articles = json.loads((self.root / f".harness/demo-content/articles.{language}.json").read_bytes())
            self.assertEqual(len(articles["items"]), 13)
            self.assertEqual(articles["pageSize"], 12)

    def test_preview_is_read_only_and_selected_collections_only(self):
        result = prepare(self.root, ["help-center"])
        self.assertEqual(result["status"], "preview")
        self.assertEqual(result["files"], ["help-center.en.json", "help-center.zh-CN.json"])
        self.assertFalse((self.root / ".harness/demo-content").exists())

    def test_apply_creates_once_then_reuses_without_overwriting(self):
        result = prepare(self.root, ["articles", "help-center", "changelog"], apply=True)
        self.assertEqual(len(result["files"]), 7)
        path = self.root / ".harness/demo-content/articles.en.json"
        before = (path.read_bytes(), path.stat().st_mtime_ns)
        again = prepare(self.root, ["articles", "help-center", "changelog"], apply=True)
        self.assertEqual(again["reused"], again["files"])
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), before)

    def test_conflict_blocks_whole_batch_and_preserves_user_data(self):
        prepare(self.root, ["articles"], apply=True)
        path = self.root / ".harness/demo-content/articles.en.json"
        path.write_text('{"userContent":"keep"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "differs"):
            prepare(self.root, ["articles", "help-center"], apply=True)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"userContent":"keep"}')
        self.assertFalse((path.parent / "help-center.zh-CN.json").exists())

    def test_missing_seed_does_not_write_partial_files(self):
        (self.root / "assets/demo/shared-cover.svg").unlink()
        with self.assertRaises(OSError):
            prepare(self.root, ["articles"], apply=True)
        self.assertFalse((self.root / ".harness/demo-content").exists())

    def test_draft_unknown_language_and_unsafe_selection_fail_before_write(self):
        for profile, collections, languages in [
            ({"status":"draft","languages":["en"]}, ["articles"], None),
            ({"status":"configured","languages":["fr"]}, ["articles"], None),
            ({"status":"configured","languages":["en-../../escape"]}, ["articles"], None),
            ({"status":"configured","languages":["en"]}, ["../../elsewhere"], None),
            ({"status":"configured","languages":["en"]}, ["articles"], ["zh-CN"]),
        ]:
            with self.subTest(profile=profile, collections=collections):
                self.profile.write_text(json.dumps(profile), encoding="utf-8")
                with self.assertRaises(ValueError):
                    prepare(self.root, collections, languages, apply=True)
                self.assertFalse((self.root / ".harness/demo-content").exists())

    def test_english_region_and_supported_subset_use_correct_locales(self):
        self.profile.write_text('{"status":"configured","languages":["en-US","fr"]}', encoding="utf-8")
        prepare(self.root, ["articles"], ["en-US"], apply=True)
        data = json.loads((self.root / ".harness/demo-content/articles.en-US.json").read_bytes())
        self.assertEqual(data["language"], "en-US")
        self.assertFalse((self.root / ".harness/demo-content/articles.fr.json").exists())

    def test_source_harness_cannot_generate_project_content(self):
        with self.assertRaisesRegex(ValueError, "independent"):
            prepare(SOURCE, ["articles"], apply=True)


if __name__ == "__main__":
    unittest.main()
