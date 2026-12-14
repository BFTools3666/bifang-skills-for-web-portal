"""质量契约回归；仅执行机器/文件检查，不冒充真实设计与浏览器验收。"""
import copy
import json
from pathlib import Path
import sys
import unittest
import subprocess
import shutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import test_audit_site as fixtures
import test_local_acceptance as local_fixtures
from audit_site import audit, PAGE_FAMILY_IDS
from site_quality import catalog, blueprint, page_plan, visual_intent, marker
from configure_site import configure

SOURCE = Path(__file__).resolve().parents[1]

class QualityPlanTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SiteAuditTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root

    def test_every_type_and_family_has_block_contract(self):
        data = catalog(SOURCE)
        self.assertEqual(set(data["families"]), set(PAGE_FAMILY_IDS))
        self.assertEqual(len(data["types"]), 5)
        for site_type in data["types"]:
            self.assertEqual(set(data["types"][site_type]["focus"]), set(PAGE_FAMILY_IDS))
            for mode in ("compact", "complete"):
                choices = {key: mode for key in PAGE_FAMILY_IDS}
                profile_path = self.root / ".harness/site-profile.json"
                original = json.loads(profile_path.read_bytes())
                profile_path.write_bytes(fixtures.json_bytes({**original, "siteType": site_type}))
                plan = fixtures.quality_plan(self.root, choices)
                page_plan(self.root, fixtures.marker("harness-page-blocks:v1", plan),
                          {"siteType": site_type}, {"families": choices})
                for family in choices:
                    spec = blueprint(data, site_type, family)
                    self.assertTrue(spec["blocks"])
                    self.assertTrue(any(b["requirement"] == "required" for b in spec["blocks"]))
                    self.assertEqual(len({b["id"] for b in spec["blocks"]}), len(spec["blocks"]))
                    for b in spec["blocks"]:
                        self.assertTrue(all(b[k] for k in ("question", "display", "layout")))
                    self.assertTrue(spec["demo"]["compact"])
                    self.assertTrue(spec["demo"]["complete"])

    def test_changelog_compact_accepts_continuous_history_complete_requires_pagination(self):
        # 同一份版本内容：精简连续展示能通过，完善缺分页不能通过。
        for site_type in catalog(SOURCE)["types"]:
            choices = {key: "omit" for key in PAGE_FAMILY_IDS}
            choices["changelog"] = "compact"
            profile_path = self.root / ".harness/site-profile.json"
            original = json.loads(profile_path.read_bytes())
            profile_path.write_bytes(fixtures.json_bytes({**original, "siteType": site_type}))
            plan = fixtures.quality_plan(self.root, choices)
            plan["families"]["changelog"]["blocks"] = [
                b for b in plan["families"]["changelog"]["blocks"] if b["id"] != "pagination"]
            page_plan(self.root, fixtures.marker("harness-page-blocks:v1", plan),
                      {"siteType": site_type}, {"families": choices})
            choices["changelog"] = "complete"
            full = fixtures.quality_plan(self.root, choices)
            full["families"]["changelog"]["blocks"] = [
                b for b in full["families"]["changelog"]["blocks"] if b["id"] != "pagination"]
            with self.assertRaisesRegex(ValueError, "missing required blocks: pagination"):
                page_plan(self.root, fixtures.marker("harness-page-blocks:v1", full),
                          {"siteType": site_type}, {"families": choices})

    def test_missing_required_block_fails_but_order_can_change(self):
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices["home"] = "compact"
        plan = fixtures.quality_plan(self.root, choices)
        plan["families"]["home"]["blocks"].reverse()
        run = lambda: page_plan(self.root, fixtures.marker("harness-page-blocks:v1", plan),
                                {"siteType": "marketing"}, {"families": choices})
        run()
        plan["families"]["home"]["blocks"].pop()
        with self.assertRaisesRegex(ValueError, "missing required"):
            run()

    def test_conditional_block_needs_explicit_decision_and_enabled_content(self):
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices["home"] = "compact"
        plan = fixtures.quality_plan(self.root, choices)
        run = lambda: page_plan(self.root, fixtures.marker("harness-page-blocks:v1", plan),
                                {"siteType": "marketing"}, {"families": choices})
        plan["families"]["home"]["conditions"]["resources"]["enabled"] = True
        with self.assertRaisesRegex(ValueError, "missing required"):
            run()
        plan["families"]["home"]["conditions"].clear()
        with self.assertRaisesRegex(ValueError, "conditional"):
            run()

    def test_marketing_compact_requires_value_and_start_content(self):
        # 精简不能省略用户收益或开始说明；调整阅读顺序不影响责任。
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices["home"] = "compact"
        plan = fixtures.quality_plan(self.root, choices)
        for block_id in ("value", "process"):
            shortened = copy.deepcopy(plan)
            shortened["families"]["home"]["blocks"] = [
                b for b in shortened["families"]["home"]["blocks"] if b["id"] != block_id]
            with self.subTest(block=block_id), self.assertRaisesRegex(ValueError, "missing required blocks: " + block_id):
                page_plan(self.root, fixtures.marker("harness-page-blocks:v1", shortened),
                          {"siteType": "marketing"}, {"families": choices})
        plan["families"]["home"]["blocks"].reverse()
        page_plan(self.root, fixtures.marker("harness-page-blocks:v1", plan),
                  {"siteType": "marketing"}, {"families": choices})

    def test_marketing_conditional_comparison_and_data_require_decision_and_content(self):
        # 不适用可省略；一旦按Brief启用，不能仅记录决定而没有页面内容。
        choices = {key: "omit" for key in PAGE_FAMILY_IDS}
        choices["home"] = "compact"
        original = fixtures.quality_plan(self.root, choices)
        specs = {b["id"]: b for b in blueprint(catalog(self.root), "marketing", "home")["blocks"]}
        run = lambda value: page_plan(self.root, fixtures.marker("harness-page-blocks:v1", value),
                                     {"siteType": "marketing"}, {"families": choices})
        run(original)
        for block_id in ("comparison", "assurance"):
            with self.subTest(block=block_id):
                plan = copy.deepcopy(original)
                plan["families"]["home"]["conditions"].pop(block_id)
                with self.assertRaisesRegex(ValueError, "decide all conditional"):
                    run(plan)
                plan = copy.deepcopy(original)
                plan["families"]["home"]["conditions"][block_id] = {"enabled": True, "reason": "Explicit relevant business need in the brief"}
                with self.assertRaisesRegex(ValueError, "missing required blocks: " + block_id):
                    run(plan)
                spec = specs[block_id]
                plan["families"]["home"]["blocks"].append({
                    "id": block_id, "content": spec["display"], "layout": spec["layoutRule"],
                    "media": "Use structured facts, no independent generated image required", "mobile": "Keep field-to-option relationships readable"})
                run(plan)

    def test_visual_needs_four_distinct_keywords_source_and_application(self):
        value = fixtures.quality_visual()
        run = lambda: visual_intent(fixtures.marker("harness-visual-intent:v1", value))
        run()
        original = copy.deepcopy(value)
        value["keywords"].pop()
        with self.assertRaisesRegex(ValueError, "four"):
            run()
        value = copy.deepcopy(original)
        value["keywords"][1]["term"] = value["keywords"][0]["term"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            run()
        value = copy.deepcopy(original)
        value["selectionSource"] = ""
        with self.assertRaisesRegex(ValueError, "source"):
            run()
        value = copy.deepcopy(original)
        value["keywords"][0]["application"] = ""
        with self.assertRaisesRegex(ValueError, "implementation"):
            run()

    def test_pre_design_cli_requires_visual_input_without_runtime(self):
        target = self.root / "visual-input.md"
        value = fixtures.quality_visual()
        target.write_text(fixtures.marker("harness-visual-intent:v1", value), encoding="utf-8")
        cmd = [sys.executable, "-X", "utf8", "-B", str(self.root / "scripts/site_quality.py"),
               "--check-visual", str(target)]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        value["keywords"].pop()
        target.write_text(fixtures.marker("harness-visual-intent:v1", value), encoding="utf-8")
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("four", result.stderr)

    def test_download_block_changes_task_with_site_type(self):
        data = catalog(SOURCE)
        def install(site_type):
            return next(b for b in blueprint(data, site_type, "downloads")["blocks"]
                        if b["id"] == "installation")
        self.assertNotEqual(install("corporate")["question"], install("product")["question"])
        self.assertIn("阅读", install("blog")["display"])
        self.assertIn("安装", install("product")["display"])

    def test_implemented_cannot_skip_visual_input_or_plan(self):
        self.fixture.write_content_stage()
        self.fixture.write_implementation()
        design = self.root / "docs/site/design.md"
        design.write_text("Only draft-first chosen", encoding="utf-8")
        result = audit(self.root, "implemented")
        self.assertEqual(result["status"], "failed")
        self.assertIn("harness-visual-intent", result["checks"][-1]["observation"])

class DemoAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.local = local_fixtures.LocalAcceptanceTests()
        self.local.setUp()
        self.addCleanup(self.local.doCleanups)
        self.root = self.local.root

    def report(self):
        path = self.local.make_report()
        structure = (self.root / "docs/site/structure.md").read_text(encoding="utf-8")
        plan = marker(structure, "harness-page-blocks:v1")
        coverage = []
        html = "<html><body>"
        for family, spec in plan["families"].items():
            for b in spec["blocks"]:
                anchor = family + "-" + b["id"]
                html += f'<section id="{anchor}"><h2>Readable content</h2><p>Detailed fixture body</p></section>'
                coverage.append({"familyId": family, "blockId": b["id"], "language": "en",
                                 "path": "index.html", "anchor": anchor})
        html += "<p>hello@studio.invalid</p></body></html>"
        (self.root / "dist/index.html").write_text(html, encoding="utf-8")
        content = self.root / "docs/site/content.md"
        text = content.read_text(encoding="utf-8").replace('"status": "resolved"', '"status": "open"')
        registry = {"schemaVersion": 1, "items": [{
            "id": "contact-demo", "kind": "contact", "status": "simulated",
            "readinessIds": ["content-reviewed"], "sourcePaths": ["index.html"],
            "artifactPaths": ["index.html"], "values": ["hello@studio.invalid"],
            "replacement": "Replace with verified contact before formal content acceptance"}]}
        content.write_text(text + "\n" + fixtures.marker("harness-demo-content:v1", registry), encoding="utf-8")
        from block_review_fixture import add_block_fixture
        def enrich(report):
            report.update(schemaVersion=3, contentMode="demo", blockCoverage=coverage)
            add_block_fixture(self.root, report, use_coverage=True)
            with (self.root / "dist/index.html").open("a", encoding="utf-8") as file:
                file.write("<p>hello@studio.invalid</p>")
        self.local.edit(path, enrich, refresh=True)
        return path

    def fail(self, path, fragment):
        self.local.assert_failed(path, fragment)

    def test_demo_allows_only_registered_replacement_and_remains_not_release_eligible(self):
        path = self.report()
        result = audit(self.root, "local", path)
        self.assertEqual(result["status"], "passed", result)
        self.assertFalse(result["releaseEligible"])
        self.local.edit(path, lambda r: r.update(contentMode="formal"), refresh=True)
        self.fail(path, "registered simulated")

    def test_readiness_closure_cannot_launder_demo_into_candidate(self):
        path = self.report()
        content = self.root / "docs/site/content.md"
        content.write_text(content.read_text(encoding="utf-8").replace('"status": "open"', '"status": "resolved"'), encoding="utf-8")
        candidate = self.local.fixture.write_candidate("formal-attempt")
        result = audit(self.root, "candidate", candidate)
        self.assertEqual(result["status"], "failed")
        self.assertIn("registered simulated", result["checks"][-1]["observation"])

    def test_preview_defects_cannot_be_exempted_by_demo(self):
        path = self.report()
        content = self.root / "docs/site/content.md"
        content.write_text(content.read_text(encoding="utf-8").replace('"status": "accepted"', '"status": "open"'), encoding="utf-8")
        self.local.edit(path, lambda r: None, refresh=True)
        self.fail(path, "preview-reviewed")

    def test_demo_requires_all_block_targets(self):
        path = self.report()
        self.local.edit(path, lambda r: r["blockCoverage"].pop())
        self.fail(path, "block coverage is incomplete")

    def test_demo_contact_exception_does_not_hide_internal_copy_or_other_emails(self):
        path = self.report()
        target = self.root / "dist/index.html"
        original = target.read_text(encoding="utf-8")
        for extra, fragment in (
            ("<p>本地设计预览</p>", "internal production note"),
            ("<p>Lorem ipsum</p>", "Lorem ipsum"),
            ("<p>other@studio.invalid</p>", "placeholder email"),
            ('<a href="mailto:hello@studio.invalid">Email</a>', "actionable demo contact"),
            ('<a href="https://example.com/">Continue</a>', "placeholder URL"),
        ):
            with self.subTest(extra=extra):
                target.write_text(original + extra, encoding="utf-8")
                self.local.edit(path, lambda r: None, refresh=True)
                self.fail(path, fragment)

    def test_demo_does_not_relax_actual_check_evidence(self):
        path = self.report()
        self.local.edit(path, lambda r: r["checks"][0].update(status="not-run"))
        self.fail(path, "must be passed")

    def test_block_targets_must_be_real_and_distinct(self):
        path = self.report()
        original = path.read_bytes()
        self.local.edit(path, lambda r: r["blockCoverage"][0].update(anchor="absent"))
        self.fail(path, "exactly once")
        path.write_bytes(original)
        self.local.edit(path, lambda r: r["blockCoverage"][0].update(anchor=r["blockCoverage"][1]["anchor"]))
        self.fail(path, "distinct targets")

class LanguagePickerTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node unavailable for isolated event test")
    def test_escape_focus_outside_and_link_selection(self):
        # 隔离 DOM 事件替身只证明处理逻辑；原生 details、画面与触控仍需浏览器实测。
        code = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const events = {};
const globals = {};
const summary = { focus() { document.activeElement = summary; } };
const link = { closest: () => link };
const outside = {};
const picker = {
  dataset: {}, open: true,
  querySelector: () => summary,
  contains: target => [picker, summary, link].includes(target),
  addEventListener: (name, fn) => { events[name] = fn; }
};
global.document = {
  readyState: "complete", activeElement: link,
  querySelectorAll: selector => selector === "[data-wh-language]" ? [picker] : [],
  addEventListener: (name, fn) => { globals[name] = fn; }
};
vm.runInThisContext(fs.readFileSync(process.argv[1], "utf8"));
let stopped = false;
events.keydown({key:"Escape", preventDefault(){}, stopPropagation(){stopped=true;}});
assert.equal(picker.open, false);
assert.equal(stopped, true);
assert.equal(document.activeElement, summary);
picker.open = true;
globals.pointerdown({target:outside});
assert.equal(picker.open, false);
picker.open = true;
events.click({target:link, button:0});
assert.equal(picker.open, false);
picker.open = true;
document.activeElement = outside;
events.focusout({relatedTarget:outside});
setTimeout(() => { assert.equal(picker.open, false); }, 5);
"""
        result = subprocess.run(["node", "-e", code, str(SOURCE / "assets/website-base/interactions.js")],
                                capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)

if __name__ == "__main__":
    unittest.main()
