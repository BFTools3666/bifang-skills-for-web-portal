"""用户例外仅放行点名模拟内容；不代替用户原话核对或网站验收。"""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import test_site_quality as quality
import test_audit_site as fixtures
from audit_site import audit, sha256_source, sha256_artifact
from content_exceptions import MARKER, snapshot
from site_quality import marker


class ContentExceptionTests(unittest.TestCase):
    def setUp(self):
        self.demo = quality.DemoAcceptanceTests()
        self.demo.setUp()
        self.addCleanup(self.demo.doCleanups)
        self.root = self.demo.root
        self.report = self.demo.report()
        self.content = self.root / "docs/site/content.md"

    def block(self, name, value):
        body = self.content.read_text(encoding="utf-8")
        pattern = r"<!--\s*" + re.escape(name) + r"\s*\{.*?\}\s*-->"
        replacement = fixtures.marker(name, value)
        body = re.sub(pattern, lambda _: replacement, body, flags=re.S) if re.search(pattern, body, re.S) else body.rstrip() + "\n\n" + replacement + "\n"
        self.content.write_text(body, encoding="utf-8")

    def permit(self, uses=None, status="active"):
        entry = marker(self.content.read_text(encoding="utf-8"), "harness-demo-content:v1")["items"][0]
        record = {"id": "retain-contact", "demoId": entry["id"], "status": status,
                  "uses": uses or ["content-acceptance", "publication"],
                  "userInstruction": "测试夹具：明确保留指定模拟邮箱，允许内容验收和公开展示。",
                  "instructionSource": "isolated test instruction, not a real user approval",
                  "confirmedOn": "2026-10-20", "snapshot": snapshot(self.root, entry)}
        self.block(MARKER, {"schemaVersion": 1, "items": [record]})
        return record

    def local(self):
        self.demo.local.edit(self.report, lambda value: value.update(contentMode="formal"), refresh=True)
        return audit(self.root, "local", self.report)

    def candidate(self):
        runtime = self.root / "docs/site/runtime.md"
        runtime.write_text(runtime.read_text(encoding="utf-8").replace('"productionOrigin": null', '"productionOrigin": "https://www.acme-marketing.com"'), encoding="utf-8")
        output = self.root / "dist/index.html"
        body = output.read_bytes()
        path = self.demo.local.fixture.write_candidate("exception-candidate")
        output.write_bytes(body)
        value = json.loads(path.read_bytes())
        value["source"]["sha256"] = sha256_source(self.root, "dist")
        value["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
        path.write_bytes(fixtures.json_bytes(value))
        return audit(self.root, "candidate", path)

    def assertFailed(self, result, fragment):
        self.assertEqual(result["status"], "failed", result)
        self.assertIn(fragment, result["checks"][-1]["observation"])

    def test_explicit_exception_preserves_simulated_identity_and_reports_it(self):
        self.permit()
        local = self.local()
        self.assertEqual(local["status"], "passed", local)
        self.assertFalse(local["releaseEligible"])
        self.assertIn("retained simulated", local["checks"][-1]["observation"])
        candidate = self.candidate()
        self.assertEqual(candidate["status"], "passed", candidate)
        self.assertIn("publication exception: contact-demo", candidate["checks"][-1]["observation"])
        self.assertEqual(marker(self.content.read_text(encoding="utf-8"), "harness-demo-content:v1")["items"][0]["status"], "simulated")

    def test_acceptance_only_does_not_allow_publication(self):
        self.permit(["content-acceptance"])
        self.assertEqual(self.local()["status"], "passed")
        self.assertFailed(self.candidate(), "registered simulated")

    def test_publication_without_acceptance_scope_is_insufficient(self):
        self.permit(["publication"])
        self.assertFailed(self.candidate(), "registered simulated")

    def test_revoked_permission_does_not_allow_formal_content(self):
        self.permit(status="revoked")
        self.assertFailed(self.local(), "registered simulated")

    def test_source_change_invalidates_exception(self):
        self.permit()
        with (self.root / "index.html").open("a", encoding="utf-8") as file:
            file.write("changed simulated content")
        self.assertFailed(self.local(), "exception is stale")

    def test_registry_scope_change_invalidates_exception(self):
        self.permit()
        data = marker(self.content.read_text(encoding="utf-8"), "harness-demo-content:v1")
        data["items"][0]["values"].append("another@studio.invalid")
        self.block("harness-demo-content:v1", data)
        self.assertFailed(self.local(), "exception is stale")

    def test_other_required_content_and_preview_defects_still_block(self):
        self.permit()
        original = marker(self.content.read_text(encoding="utf-8"), "harness-content-readiness:v1")
        data = copy.deepcopy(original)
        data["mustChange"].append({"id": "real-price", "status": "open", "location": "pricing", "issue": "Real price required"})
        self.block("harness-content-readiness:v1", data)
        self.assertFailed(self.local(), "real-price")
        data = copy.deepcopy(original)
        data["previewAdjustments"][0]["status"] = "open"
        self.block("harness-content-readiness:v1", data)
        self.assertFailed(self.local(), "preview-reviewed")

    def test_fake_contact_action_and_unrun_checks_are_not_exempt(self):
        self.permit()
        output = self.root / "dist/index.html"
        original = output.read_text(encoding="utf-8")
        output.write_text(original + '<a href="mailto:hello@studio.invalid">Contact</a>', encoding="utf-8")
        self.assertFailed(self.local(), "actionable demo contact")
        output.write_text(original, encoding="utf-8")
        self.demo.local.edit(self.report, lambda value: value["checks"][0].update(status="not-run"), refresh=True)
        self.assertFailed(audit(self.root, "local", self.report), "must be passed")

    def test_instruction_source_and_named_item_are_required(self):
        for field, value, fragment in (("instructionSource", "", "must be nonempty"), ("demoId", "unknown", "reference a simulated item"), ("uses", ["anything"], "supported unique purposes")):
            with self.subTest(field=field):
                record = self.permit()
                record[field] = value
                self.block(MARKER, {"schemaVersion": 1, "items": [record]})
                self.assertFailed(self.local(), fragment)

    def test_content_document_source_has_no_self_referential_digest(self):
        data = marker(self.content.read_text(encoding="utf-8"), "harness-demo-content:v1")
        data["items"][0]["sourcePaths"] = ["docs/site/content.md"]
        self.block("harness-demo-content:v1", data)
        self.permit()
        self.assertEqual(self.local()["status"], "passed")

    def test_snapshot_command_does_not_grant_permission(self):
        before = self.content.read_bytes()
        script = Path(__file__).resolve().parents[1] / "scripts/content_exceptions.py"
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(script), "--project-root", str(self.root), "--snapshot", "contact-demo"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(set(json.loads(result.stdout)), {"itemSha256", "sourceFiles"})
        self.assertEqual(before, self.content.read_bytes())
        self.assertFailed(self.local(), "registered simulated")


if __name__ == "__main__":
    unittest.main()
