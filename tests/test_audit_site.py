"""验证站点阶段审计不会把配置、文档或模板误判为真实候选。"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

import audit_site as audit_module
from audit_site import (
    PAGE_FAMILY_IDS, audit, normalize_content_readiness, normalize_page_families,
    normalize_runtime, normalize_system_outputs, parse_content_readiness,
    parse_page_families, parse_system_outputs, sha256_artifact, sha256_source,
)
from configure_site import configure
from initialize_site import initialize
from integrate_analytics import integrate


def json_bytes(value: object) -> bytes:
    """生成与项目事实相同的稳定 JSON 字节。"""
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def marker(name: str, value: object) -> str:
    """生成测试项目使用的受管 Markdown 机器块。"""
    return f"<!-- {name}\n{json.dumps(value, ensure_ascii=False, indent=2)}\n-->"


def quality_plan(root, choices):
    """测试计划只校验契约，不作为真实网站设计或浏览器证据。"""
    from site_quality import catalog, blueprint
    data = catalog(root)
    profile = json.loads((root / ".harness/site-profile.json").read_bytes())
    plans = {}
    for family, mode in choices.items():
        if mode == "omit":
            continue
        spec = blueprint(data, profile["siteType"], family)
        triggered = set()
        if family == "home" and profile["siteType"] == "marketing" and any(
                choices[k] != "omit" for k in ("articles", "news", "help-center")):
            triggered.add("resources")
        if family == "home" and profile["siteType"] == "corporate" and choices["news"] != "omit":
            triggered.add("news")
        plans[family] = {
            "focus": spec["focus"],
            "conditions": {b["id"]: {"enabled": b["id"] in triggered, "reason": "Fixture selected-column condition"}
                           for b in spec["blocks"] if b["requirement"] == "conditional"},
            "blocks": [{"id": b["id"], "content": "Fixture content plan",
                        "layout": b["layout"], "media": "Fixture media plan",
                        "mobile": "Fixture stacked reading order"}
                       for b in spec["blocks"] if b["requirement"] == "required" or
                       (b["requirement"] == "complete" and mode == "complete") or b["id"] in triggered],
        }
    return {"schemaVersion": 1, "siteType": profile["siteType"], "families": plans}


def quality_visual():
    """包含四个实际不同约束的机器夹具；不伪称用户真的选了此方案。"""
    return {"schemaVersion": 1, "selectionSource": "Synthetic user selection fixture",
            "brand": {"status": "delegated", "input": "Fixture delegation",
                      "decision": "Fixture palette decision"}, "mode": "draft-first",
            "keywords": [{"term": term, "dimension": dim, "application": application}
                         for term, dim, application in (
                             ("professional", "emotion", "Clear editorial hierarchy"),
                             ("spacious", "layout", "Bounded reading width"),
                             ("warm", "color", "Warm neutral surfaces"),
                             ("line-icons", "graphics", "Consistent line icons"))]}


class SiteAuditTests(unittest.TestCase):
    """在真实初始化下游中逐级制造并核对阶段事实。"""

    def setUp(self) -> None:
        self.sandbox = tempfile.TemporaryDirectory(prefix="site-audit-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.root = Path(self.sandbox.name).resolve() / "site"
        initialize(SOURCE, self.root, "Audit fixture", "audit-fixture", True)
        configure(self.root, {
            "schemaVersion": 3, "status": "configured", "siteType": "marketing",
            "method": "plain-static", "defaultLanguage": "en", "multilingual": False,
        }, True)

    def write_site_document(self, name: str, template: str, addition: str) -> None:
        """从保留模板产生一个明确修改过的下游事实。"""
        target = self.root / "docs" / "site" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = (self.root / "templates" / template).read_text(encoding="utf-8")
        target.write_text(text + "\n" + addition + "\n", encoding="utf-8")

    def write_content_stage(self, *, source: str = "default", first: str = "adopt",
                            readiness: dict | None = None,
                            families: dict[str, str] | None = None) -> None:
        """物化多页站默认系统输出和内容文档。"""
        self.write_site_document("brief.md", "brief.md", "确认：测试受众与目标。")
        outputs = {key: "omit" for key in (
            "notFound", "sitemap", "robots", "feed", "search", "pwa",
            "securityTxt", "adsTxt", "extraErrorPages",
        )}
        for key in ("notFound", "sitemap", "robots"):
            outputs[key] = first
        family_choices = {family_id: "omit" for family_id in PAGE_FAMILY_IDS}
        family_choices["home"] = "complete"
        if families is not None:
            family_choices = families
        structure = "\n\n".join((
            "# Final structure",
            marker("harness-system-outputs:v1", {
                "schemaVersion": 1, "source": source, "outputs": outputs,
            }),
            marker("harness-page-families:v1", {
                "schemaVersion": 1, "families": family_choices,
            }),
            marker("harness-page-blocks:v1", quality_plan(self.root, family_choices)),
            "Confirmed final structure.",
        ))
        if readiness is None:
            readiness = {
                "schemaVersion": 1,
                "sourceDescription": {
                    "status": "provided", "text": "Reviewed source material from the project owner.",
                },
                "followUpQuestions": [{
                    "id": "questions-reviewed", "status": "not-applicable",
                    "question": "Are material fact questions still open?", "answer": "None found",
                }],
                "mustChange": [{
                    "id": "content-reviewed", "status": "resolved", "location": "all-pages",
                    "issue": "No blocking content issue remained after review",
                }],
                "previewAdjustments": [{
                    "id": "preview-reviewed", "status": "accepted", "location": "all-pages",
                    "issue": "Fixture preview scope was reviewed and accepted",
                }],
            }
        content = "\n\n".join((
            "# Final content",
            marker("harness-content-readiness:v1", readiness),
            "Confirmed production content.",
        ))
        site = self.root / "docs" / "site"
        site.mkdir(parents=True, exist_ok=True)
        (site / "structure.md").write_text(structure + "\n", encoding="utf-8")
        (site / "content.md").write_text(content + "\n", encoding="utf-8")

    def write_implementation(self, production_origin: str | None = "https://www.acme-marketing.com") -> None:
        """建立纯静态实现阶段所需的设计、运行事实和入口。"""
        self.write_site_document("design.md", "design.md", "确认设计：响应式基线。")
        design_path = self.root / "docs/site/design.md"
        import re
        design = re.sub(r"<!--\s*harness-visual-intent:v1.*?-->", lambda _: marker(
            "harness-visual-intent:v1", quality_visual()), design_path.read_text(encoding="utf-8"), flags=re.S)
        design_path.write_text(design, encoding="utf-8")
        site = self.root / "docs" / "site"
        runtime = "\n\n".join((
            "# Runtime",
            marker("harness-runtime:v2", {
                "schemaVersion": 2, "method": "plain-static", "artifactPath": "dist",
                "productionOrigin": production_origin,
            }),
        ))
        (site / "runtime.md").write_text(
            runtime + "\n实际命令：python -m http.server。\n", encoding="utf-8")
        (self.root / "index.html").write_text(
            "<!doctype html><html><head><title>Site</title></head><body>Site</body></html>\n",
            encoding="utf-8",
        )

    def write_candidate(self, candidate_id: str = "fixture-1") -> Path:
        """建立摘要与证据均绑定当前字节的最小通过候选。"""
        artifact = self.root / "dist"
        artifact.mkdir(exist_ok=True)
        (artifact / "index.html").write_text("candidate\n", encoding="utf-8")
        (artifact / "404.html").write_text("not found\n", encoding="utf-8")
        (artifact / "sitemap.xml").write_text("<urlset/>\n", encoding="utf-8")
        (artifact / "robots.txt").write_text("User-agent: *\n", encoding="utf-8")
        release = self.root / "release" / candidate_id
        release.mkdir(parents=True)
        check_ids = (
            "content", "navigation", "responsive", "accessibility", "seo",
            "system-outputs", "analytics", "performance", "build",
            "module-components", "delivery",
        )
        evidence = {}
        for check_id in check_ids:
            path = release / f"{check_id}.txt"
            path.write_text(f"observed {check_id}\n", encoding="utf-8")
            evidence[check_id] = {
                "path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        def digest(relative: str) -> str:
            return hashlib.sha256((self.root / relative).read_bytes()).hexdigest()
        manifest = {
            "schemaVersion": 1, "candidateId": candidate_id, "status": "passed",
            "source": {"commit": None, "sha256": sha256_source(self.root, "dist")},
            "inputs": {
                "siteProfileSha256": digest(".harness/site-profile.json"),
                "analyticsSha256": digest(".harness/analytics.json"),
                "structureSha256": digest("docs/site/structure.md"),
                "runtimeSha256": digest("docs/site/runtime.md"),
            },
            "build": {"command": "copy verified source", "environment": "unit-test", "exitCode": 0},
            "artifact": {"path": "dist", "sha256": sha256_artifact(artifact), "deploymentId": None},
            "checks": [{
                "id": check_id, "status": "passed", "environment": "unit-test",
                "observation": "observed", "evidence": [evidence[check_id]],
            } for check_id in check_ids],
            "remainingRisks": [],
            "note": "unit-test candidate",
        }
        path = release / "manifest.json"
        path.write_bytes(json_bytes(manifest))
        return path

    def test_configured_requires_filled_brief_and_reports_reached_stage(self) -> None:
        """仅保存 profile 不算完成需求配置；填写 Brief 后只到 configured。"""
        result = audit(self.root, "configured")
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["reachedStage"])
        self.write_site_document("brief.md", "brief.md", "确认：测试需求。")
        result = audit(self.root, "configured")
        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["reachedStage"], "configured")
        self.assertEqual(audit(self.root, "content")["reachedStage"], "configured")

    def test_content_requires_machine_readable_final_decisions_and_content(self) -> None:
        """原始模板、悬空决定和不匹配的默认包都不能达到内容阶段。"""
        self.write_site_document("brief.md", "brief.md", "确认：测试需求。")
        site = self.root / "docs" / "site"
        (site / "structure.md").write_text(
            (self.root / "templates/content-structure.md").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(audit(self.root, "content")["status"], "failed")
        self.write_content_stage(first="omit")
        self.assertEqual(audit(self.root, "content")["status"], "failed")
        self.write_content_stage()
        self.assertEqual(audit(self.root, "content")["status"], "passed")

    def test_user_system_output_choices_can_override_defaults(self) -> None:
        """用户来源允许逐项覆盖，但仍必须全部明确。"""
        value = {
            "schemaVersion": 1, "source": "user",
            "outputs": {key: "omit" for key in (
                "notFound", "sitemap", "robots", "feed", "search", "pwa",
                "securityTxt", "adsTxt", "extraErrorPages",
            )},
        }
        text = "<!-- harness-system-outputs:v1\n" + json.dumps(value) + "\n-->"
        self.assertEqual(parse_system_outputs(text, "multi-page")["source"], "user")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            parse_system_outputs(text + text, "multi-page")
        for invalid_version in (True, 1.0):
            invalid = {**value, "schemaVersion": invalid_version}
            with self.subTest(schemaVersion=invalid_version), self.assertRaisesRegex(
                    ValueError, "schemaVersion"):
                normalize_system_outputs(invalid, "multi-page")

    def test_single_page_default_omits_all_system_outputs(self) -> None:
        """single-page 默认包全部省略，任何默认采用值都会被拒绝。"""
        outputs = {key: "omit" for key in (
            "notFound", "sitemap", "robots", "feed", "search", "pwa",
            "securityTxt", "adsTxt", "extraErrorPages",
        )}
        value = {"schemaVersion": 1, "source": "default", "outputs": outputs}
        text = "<!-- harness-system-outputs:v1\n" + json.dumps(value) + "\n-->"
        self.assertEqual(parse_system_outputs(text, "single-page")["outputs"], outputs)
        value["outputs"]["notFound"] = "adopt"
        changed = "<!-- harness-system-outputs:v1\n" + json.dumps(value) + "\n-->"
        with self.assertRaisesRegex(ValueError, "pageStructure"):
            parse_system_outputs(changed, "single-page")

    def test_page_families_require_exact_choices_and_a_real_home(self) -> None:
        """十八个页面族必须逐项物化，首页不能被省略或留作 pending。"""
        families = {family_id: "omit" for family_id in PAGE_FAMILY_IDS}
        families["home"] = "compact"
        value = {"schemaVersion": 1, "families": families}
        text = marker("harness-page-families:v1", value)
        self.assertEqual(parse_page_families(text)["families"]["home"], "compact")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            parse_page_families(text + text)
        invalid = {**families, "home": "omit"}
        with self.assertRaisesRegex(ValueError, "home"):
            normalize_page_families({"schemaVersion": 1, "families": invalid})
        invalid = dict(families)
        invalid.pop("terms")
        with self.assertRaisesRegex(ValueError, "exact supported"):
            normalize_page_families({"schemaVersion": 1, "families": invalid})
        invalid = {**families, "pricing": "pending"}
        with self.assertRaisesRegex(ValueError, "omit, compact or complete"):
            normalize_page_families({"schemaVersion": 1, "families": invalid})

    def test_content_readiness_accepts_all_final_states_and_open_during_content(self) -> None:
        """内容阶段允许待追问，并接受三类清单各自声明的完整状态集合。"""
        readiness = {
            "schemaVersion": 1,
            "sourceDescription": {
                "status": "provided", "text": "Materials supplied by the accountable owner.",
            },
            "followUpQuestions": [
                {"id": "question-open", "status": "open", "question": "Who approves?", "answer": ""},
                {"id": "question-answered", "status": "answered", "question": "Which region?", "answer": "APAC"},
                {"id": "question-na", "status": "not-applicable", "question": "Which tax?", "answer": "No pricing page"},
            ],
            "mustChange": [
                {"id": "must-open", "status": "open", "location": "home.hero", "issue": "Confirm headline"},
                {"id": "must-resolved", "status": "resolved", "location": "about", "issue": "Replace claim"},
                {"id": "must-removed", "status": "removed", "location": "pricing", "issue": "No source"},
            ],
            "previewAdjustments": [
                {"id": "preview-open", "status": "open", "location": "mobile-nav", "issue": "Review wrap"},
                {"id": "preview-resolved", "status": "resolved", "location": "footer", "issue": "Fix spacing"},
                {"id": "preview-accepted", "status": "accepted", "location": "hero", "issue": "Approved crop"},
            ],
        }
        readiness_marker = marker("harness-content-readiness:v1", readiness)
        parsed = parse_content_readiness(readiness_marker)
        self.assertEqual(parsed["followUpQuestions"][0]["status"], "open")
        with self.assertRaisesRegex(ValueError, "exactly one"):
            parse_content_readiness(readiness_marker + readiness_marker)
        self.write_content_stage(readiness=readiness)
        self.assertEqual(audit(self.root, "content")["status"], "passed")

    def test_content_readiness_rejects_incomplete_sources_fields_answers_and_duplicate_ids(self) -> None:
        """来源说明、精确字段、已结束回答和跨列表 ID 唯一性均失败关闭。"""
        base = {
            "schemaVersion": 1,
            "sourceDescription": {"status": "provided", "text": "Owner supplied source material."},
            "followUpQuestions": [{
                "id": "question-base", "status": "not-applicable",
                "question": "Any question?", "answer": "None",
            }],
            "mustChange": [{
                "id": "must-base", "status": "resolved", "location": "all-pages",
                "issue": "Reviewed",
            }],
            "previewAdjustments": [{
                "id": "preview-base", "status": "accepted", "location": "all-pages",
                "issue": "Reviewed",
            }],
        }
        cases = []
        cases.append(({**base, "sourceDescription": {"status": "provided", "text": " short "}},
                      "sourceDescription"))
        cases.append(({**base, "followUpQuestions": [{
            "id": "question", "status": "answered", "question": "Approved?", "answer": "",
        }]}, "nonempty answer"))
        cases.append(({**base, "mustChange": [{
            "id": "must", "status": "resolved", "location": "hero", "issue": "done", "extra": True,
        }]}, "exact supported fields"))
        cases.append(({**base,
                       "followUpQuestions": [{
                           "id": "duplicate", "status": "open", "question": "Approved?", "answer": "",
                       }],
                       "previewAdjustments": [{
                           "id": "duplicate", "status": "accepted", "location": "hero", "issue": "Reviewed",
                       }]}, "globally unique"))
        cases.append(({**base, "previewAdjustments": []}, "nonempty list"))
        for value, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                normalize_content_readiness(value)

    def test_implemented_requires_design_runtime_and_method_anchor(self) -> None:
        """内容文档不能冒充已实现网站，入口和运行事实齐全后才通过。"""
        self.write_content_stage()
        self.assertEqual(audit(self.root, "implemented")["reachedStage"], "content")
        self.write_implementation()
        result = audit(self.root, "implemented")
        self.assertEqual(result["status"], "passed")
        (self.root / "index.html").unlink()
        self.assertEqual(audit(self.root, "implemented")["status"], "failed")

    def test_runtime_machine_block_binds_method_and_fixed_artifact_path(self) -> None:
        """实现方式决定唯一产物目录，布尔版本、重复块和候选改道均失败。"""
        self.write_content_stage()
        self.write_implementation()
        runtime_path = self.root / "docs/site/runtime.md"
        runtime_text = runtime_path.read_text(encoding="utf-8")
        self.assertEqual(audit(self.root, "implemented")["status"], "passed")
        with self.assertRaisesRegex(ValueError, "schemaVersion"):
            normalize_runtime({
                "schemaVersion": True, "method": "plain-static", "artifactPath": "dist",
                "productionOrigin": "https://www.acme-marketing.com",
            }, "plain-static")

        runtime_path.write_text(runtime_text + runtime_text, encoding="utf-8")
        self.assertIn("exactly one", audit(
            self.root, "implemented",
        )["checks"][-1]["observation"])
        runtime_path.write_text(runtime_text.replace(
            "harness-runtime:v2", "harness-runtime:v1"), encoding="utf-8")
        self.assertIn("harness-runtime:v2", audit(
            self.root, "implemented",
        )["checks"][-1]["observation"])
        runtime_path.write_text(runtime_text.replace(
            '"artifactPath": "dist"', '"artifactPath": "public"'), encoding="utf-8")
        self.assertIn("must be dist", audit(
            self.root, "implemented",
        )["checks"][-1]["observation"])

        runtime_path.write_text(runtime_text, encoding="utf-8")
        manifest_path = self.write_candidate("runtime-path")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["artifact"]["path"] = "public"
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("runtime artifactPath", audit(
            self.root, "candidate", manifest_path,
        )["checks"][-1]["observation"])

    def test_runtime_v2_allows_unknown_origin_during_implementation_but_requires_it_for_candidate(self) -> None:
        """实现阶段可暂缺正式 origin，候选必须绑定经过严格校验的公开 HTTPS origin。"""
        self.write_content_stage()
        self.write_implementation(None)
        self.assertEqual(audit(self.root, "implemented")["status"], "passed")
        manifest_path = self.write_candidate("origin-required")
        result = audit(self.root, "candidate", manifest_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("non-null runtime productionOrigin", result["checks"][-1]["observation"])
        with self.assertRaisesRegex(ValueError, "special-use|reserved example"):
            normalize_runtime({
                "schemaVersion": 2, "method": "plain-static", "artifactPath": "dist",
                "productionOrigin": "https://example.com",
            }, "plain-static")

    def test_enabled_analytics_requires_runtime_origin_in_its_allowlist(self) -> None:
        """启用分析时，运行时正式 origin 不能与分析允许域名分裂。"""
        self.write_content_stage()
        self.write_implementation("https://www.other-marketing.com")
        analytics = {
            "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"],
            "productionOrigins": ["https://www.acme-marketing.com"],
            "providers": [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
            "events": [{"name": "cta_click", "parameters": ["cta_id"]}],
        }
        (self.root / ".harness/analytics.json").write_bytes(json_bytes(analytics))
        self.write_site_document("conversion.md", "conversion.md", "确认：同意后加载。")
        result = audit(self.root, "implemented")
        self.assertEqual(result["status"], "failed")
        self.assertIn("runtime productionOrigin", result["checks"][-1]["observation"])

    def test_enabled_analytics_requires_current_runtime_integration(self) -> None:
        """启用分析但没有接入清单时，实现阶段失败。"""
        self.write_content_stage()
        self.write_implementation()
        analytics = {
            "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"], "productionOrigins": ["https://www.acme-marketing.com"],
            "providers": [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
            "events": [{"name": "cta_click", "parameters": ["cta_id"]}],
        }
        (self.root / ".harness/analytics.json").write_bytes(json_bytes(analytics))
        self.write_site_document("conversion.md", "conversion.md", "确认：同意后加载。")
        result = audit(self.root, "implemented")
        self.assertEqual(result["status"], "failed")
        self.assertIn("analytics", result["checks"][-1]["observation"])

    def test_current_analytics_integration_satisfies_implemented_stage(self) -> None:
        """接入工具形成的当前清单可通过；配置字节变化会使实现阶段重新失败。"""
        self.write_content_stage()
        self.write_implementation()
        analytics = {
            "schemaVersion": 1, "enabled": True, "loadPolicy": "after-consent",
            "environments": ["production"], "productionOrigins": ["https://www.acme-marketing.com"],
            "providers": [{"type": "google-analytics", "measurementId": "G-ABCD1234"}],
            "events": [{"name": "cta_click", "parameters": ["cta_id"]}],
        }
        analytics_path = self.root / ".harness/analytics.json"
        analytics_path.write_bytes(json_bytes(analytics))
        self.write_site_document("conversion.md", "conversion.md", "确认：同意后加载。")
        integrate(self.root, ["index.html"], True)
        self.assertEqual(audit(self.root, "implemented")["status"], "passed")
        analytics["providers"][0]["measurementId"] = "G-CHANGED1234"
        analytics_path.write_bytes(json_bytes(analytics))
        result = audit(self.root, "implemented")
        self.assertEqual(result["status"], "failed")
        self.assertIn("current", result["checks"][-1]["observation"])

    def test_candidate_binds_inputs_artifact_and_required_evidence(self) -> None:
        """当前候选通过；修改输入、源码、产物或证据后同一清单立即过期。"""
        self.write_content_stage()
        self.write_implementation()
        manifest = self.write_candidate()
        result = audit(self.root, "candidate", manifest)
        self.assertEqual(result["status"], "passed", result)
        (self.root / "docs/site/runtime.md").write_text("changed\n", encoding="utf-8")
        self.assertEqual(audit(self.root, "candidate", manifest)["status"], "failed")
        self.write_implementation()
        manifest = self.write_candidate("fixture-2")
        (self.root / "dist/index.html").write_text("tampered\n", encoding="utf-8")
        result = audit(self.root, "candidate", manifest)
        self.assertEqual(result["status"], "failed")
        self.assertIn("artifact sha256", result["checks"][-1]["observation"])

        (self.root / "dist/index.html").write_text("candidate\n", encoding="utf-8")
        manifest = self.write_candidate("fixture-3")
        (self.root / "index.html").write_text("source changed\n", encoding="utf-8")
        result = audit(self.root, "candidate", manifest)
        self.assertEqual(result["status"], "failed")
        self.assertIn("source sha256", result["checks"][-1]["observation"])

        self.write_implementation()
        manifest = self.write_candidate("fixture-4")
        (manifest.parent / "content.txt").write_text("evidence changed\n", encoding="utf-8")
        result = audit(self.root, "candidate", manifest)
        self.assertEqual(result["status"], "failed")
        self.assertIn("evidence sha256", result["checks"][-1]["observation"])

    def test_candidate_rejects_open_content_readiness_items(self) -> None:
        """内容阶段可保留 open，候选阶段必须在三类清单中全部关闭。"""
        for index, (field, item) in enumerate((
            ("followUpQuestions", {
                "id": "open-question", "status": "open",
                "question": "Who approves this?", "answer": "",
            }),
            ("mustChange", {
                "id": "open-must", "status": "open", "location": "home.hero",
                "issue": "Headline lacks approval",
            }),
            ("previewAdjustments", {
                "id": "open-preview", "status": "open", "location": "mobile-nav",
                "issue": "Small viewport remains unchecked",
            }),
        )):
            with self.subTest(field=field):
                readiness = {
                    "schemaVersion": 1,
                    "sourceDescription": {
                        "status": "provided", "text": "Owner supplied production source material.",
                    },
                    "followUpQuestions": [{
                        "id": "question-closed", "status": "not-applicable",
                        "question": "Any other questions?", "answer": "None",
                    }],
                    "mustChange": [{
                        "id": "must-closed", "status": "resolved", "location": "all-pages",
                        "issue": "Content reviewed",
                    }],
                    "previewAdjustments": [{
                        "id": "preview-closed", "status": "accepted", "location": "all-pages",
                        "issue": "Preview reviewed",
                    }],
                }
                readiness[field] = [item]
                self.write_content_stage(readiness=readiness)
                self.assertEqual(audit(self.root, "content")["status"], "passed")
                self.write_implementation()
                manifest_path = self.write_candidate(f"open-readiness-{index}")
                result = audit(self.root, "candidate", manifest_path)
                self.assertEqual(result["status"], "failed")
                self.assertIn(item["id"], result["checks"][-1]["observation"])

    def test_candidate_requires_module_components_and_delivery_checks(self) -> None:
        """模块契约与交付链路均属于候选基础必检，不能靠其他检查替代。"""
        self.write_content_stage()
        self.write_implementation()
        for index, check_id in enumerate(("module-components", "delivery")):
            with self.subTest(check_id=check_id):
                manifest_path = self.write_candidate(f"missing-check-{index}")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["checks"] = [
                    item for item in manifest["checks"] if item["id"] != check_id
                ]
                manifest_path.write_bytes(json_bytes(manifest))
                result = audit(self.root, "candidate", manifest_path)
                self.assertEqual(result["status"], "failed")
                self.assertIn(check_id, result["checks"][-1]["observation"])

    def test_candidate_rejects_obvious_demo_placeholders_and_reports_artifact_path(self) -> None:
        """正式产物中的演示品牌、邮箱、填充正文和占位电话会阻断候选。"""
        self.write_content_stage()
        self.write_implementation()
        cases = (
            "Contact reserved@example.com",
            "Contact example@youremail.com",
            "Write to hello@yourdomain.com",
            "某某公司",
            "Your Company",
            "Lorem ipsum dolor sit amet",
            "Call 123-456-7890",
            "示例品牌",
            "测试的公司名称",
            "DemoCompany",
            "请替换这里的标题",
            "联系方式待补",
            "TODO: replace the pricing copy",
            "{{company}}",
            "[Company Name]",
            '<a href="https://example.com/contact">Contact</a>',
            '<a href="https://www.yourdomain.com/contact">Contact</a>',
        )
        for index, placeholder in enumerate(cases):
            with self.subTest(placeholder=placeholder):
                manifest_path = self.write_candidate(f"placeholder-{index}")
                artifact = self.root / "dist"
                (artifact / "index.html").write_text(placeholder + "\n", encoding="utf-8")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["artifact"]["sha256"] = sha256_artifact(artifact)
                manifest_path.write_bytes(json_bytes(manifest))
                result = audit(self.root, "candidate", manifest_path)
                self.assertEqual(result["status"], "failed")
                self.assertIn("index.html", result["checks"][-1]["observation"])
                self.assertIn("placeholder", result["checks"][-1]["observation"])

        manifest_path = self.write_candidate("legitimate-domain-words")
        artifact = self.root / "dist"
        (artifact / "index.html").write_text(
            "预约产品演示，了解自动化测试功能和示例用法。"
            " 联系 examples@acme.com 或 hello@examplelabs.com，"
            "访问 https://www.examplesoftware.com。\n",
            encoding="utf-8",
        )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["artifact"]["sha256"] = sha256_artifact(artifact)
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertEqual(audit(self.root, "candidate", manifest_path)["status"], "passed")

    def test_candidate_rejects_internal_copy_in_frontend_json(self) -> None:
        """独立产物附带的数据同样属于交付范围，不能只检查首页可见正文。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("internal-copy")
        payload = self.root / "dist/copy.json"
        payload.write_text(json.dumps({"footer": "公开联系方式尚未提供"}, ensure_ascii=True),
                           encoding="utf-8")
        manifest = json.loads(manifest_path.read_bytes())
        manifest["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
        manifest_path.write_bytes(json_bytes(manifest))
        result = audit(self.root, "candidate", manifest_path)
        self.assertEqual(result["status"], "failed", result)
        self.assertIn("internal production note: copy.json", result["checks"][-1]["observation"])

    def test_candidate_artifact_matches_materialized_default_system_outputs(self) -> None:
        """清单自报通过不能掩盖默认采用的 robots/404/sitemap 在产物中缺失。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("system-output-mismatch")
        (self.root / "dist/robots.txt").unlink()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
        manifest_path.write_bytes(json_bytes(manifest))
        result = audit(self.root, "candidate", manifest_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("system output robots", result["checks"][-1]["observation"])

    def test_candidate_rejects_system_outputs_hidden_in_asset_directories(self) -> None:
        """资源目录中的同名文件不能冒充公开的 404 或 sitemap 系统路径。"""
        self.write_content_stage()
        self.write_implementation()
        for candidate_id, filename, output_id in (
            ("misplaced-404", "404.html", "notFound"),
            ("misplaced-sitemap", "sitemap.xml", "sitemap"),
        ):
            with self.subTest(filename=filename):
                manifest_path = self.write_candidate(candidate_id)
                (self.root / "dist" / filename).unlink()
                assets = self.root / "dist" / "assets"
                assets.mkdir(exist_ok=True)
                (assets / filename).write_text("misplaced\n", encoding="utf-8")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["artifact"]["sha256"] = sha256_artifact(self.root / "dist")
                manifest_path.write_bytes(json_bytes(manifest))
                result = audit(self.root, "candidate", manifest_path)
                self.assertEqual(result["status"], "failed")
                self.assertIn(f"system output {output_id}", result["checks"][-1]["observation"])
                (assets / filename).unlink()
                (self.root / "dist" / filename).write_text("restored\n", encoding="utf-8")

    def test_candidate_rejects_boolean_types_path_aliases_and_reused_evidence(self) -> None:
        """Python bool 与 Windows/父级路径别名不能绕过清单，证据不能跨检查复用。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("strict-1")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        manifest["schemaVersion"] = True
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("schemaVersion", audit(self.root, "candidate", manifest_path)["checks"][-1]["observation"])

        manifest["schemaVersion"] = 1
        manifest["build"]["exitCode"] = False
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("exitCode", audit(self.root, "candidate", manifest_path)["checks"][-1]["observation"])

        manifest["build"]["exitCode"] = 0
        manifest["checks"][0]["evidence"][0]["path"] = "C:/evidence.txt"
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("POSIX path", audit(self.root, "candidate", manifest_path)["checks"][-1]["observation"])

        manifest = json.loads(self.write_candidate("strict-2").read_text(encoding="utf-8"))
        strict_path = self.root / "release/strict-2/manifest.json"
        manifest["checks"][1]["evidence"] = manifest["checks"][0]["evidence"]
        strict_path.write_bytes(json_bytes(manifest))
        self.assertIn("unique", audit(self.root, "candidate", strict_path)["checks"][-1]["observation"])

    def test_candidate_rejects_unknown_fields_and_invalid_deployment_id(self) -> None:
        """候选事实对象只允许受支持字段，部署标识只能为空值或非空字符串。"""
        self.write_content_stage()
        self.write_implementation()
        cases = (
            ("top", lambda value: value.update({"unexpected": "value"}), "manifest"),
            ("build", lambda value: value["build"].update({"unexpected": "value"}), "build"),
            ("artifact", lambda value: value["artifact"].update({"unexpected": "value"}), "artifact"),
            ("check", lambda value: value["checks"][0].update({"unexpected": "value"}), "check"),
        )
        for name, mutate, message in cases:
            with self.subTest(name=name):
                manifest_path = self.write_candidate(f"fields-{name}")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                mutate(manifest)
                manifest_path.write_bytes(json_bytes(manifest))
                self.assertIn(message, audit(
                    self.root, "candidate", manifest_path,
                )["checks"][-1]["observation"])

        for index, deployment_id in enumerate(("", "   ", False, 42)):
            with self.subTest(deploymentId=deployment_id):
                manifest_path = self.write_candidate(f"deployment-{index}")
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["artifact"]["deploymentId"] = deployment_id
                manifest_path.write_bytes(json_bytes(manifest))
                self.assertIn("deploymentId", audit(
                    self.root, "candidate", manifest_path,
                )["checks"][-1]["observation"])

    def test_candidate_evidence_is_unique_by_hardlink_identity(self) -> None:
        """不同路径名指向同一硬链接文件时不能冒充两项独立证据。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("hardlink-evidence")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        original = manifest_path.parent / manifest["checks"][0]["evidence"][0]["path"]
        alias = manifest_path.parent / "hardlink-alias.txt"
        try:
            os.link(original, alias)
        except OSError as exc:
            self.skipTest(f"hard links unavailable: {exc}")
        manifest["checks"][1]["evidence"] = [{
            "path": alias.name,
            "sha256": hashlib.sha256(alias.read_bytes()).hexdigest(),
        }]
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("unique", audit(
            self.root, "candidate", manifest_path,
        )["checks"][-1]["observation"])

    @unittest.skipUnless(os.name == "nt", "Windows path aliases are host-specific")
    def test_candidate_evidence_is_unique_by_windows_case_alias(self) -> None:
        """Windows 大小写路径别名不能绕过证据物理身份去重。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("case-evidence")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        first = manifest["checks"][0]["evidence"][0]
        manifest["checks"][1]["evidence"] = [{
            "path": first["path"].upper(), "sha256": first["sha256"],
        }]
        manifest_path.write_bytes(json_bytes(manifest))
        self.assertIn("unique", audit(
            self.root, "candidate", manifest_path,
        )["checks"][-1]["observation"])

    def test_candidate_tail_rereads_inputs(self) -> None:
        """输入在首次核对后改变时，尾部复读必须使候选失败。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("changing-input")
        real_hash = audit_module.sha256_source
        calls = 0

        def hash_then_change(root: Path, artifact_relative: str):
            nonlocal calls
            result = real_hash(root, artifact_relative)
            calls += 1
            if calls == 1:
                path = self.root / ".harness/analytics.json"
                path.write_bytes(path.read_bytes() + b" ")
            return result

        with mock.patch.object(audit_module, "sha256_source", side_effect=hash_then_change):
            result = audit(self.root, "candidate", manifest_path)
        self.assertIn("inputs changed during audit", result["checks"][-1]["observation"])

    def test_candidate_tail_rereads_artifact(self) -> None:
        """产物在首次摘要后改变时，尾部复读必须使候选失败。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("changing-artifact")
        real_hash = audit_module.sha256_artifact
        calls = 0

        def hash_then_change(path: Path):
            nonlocal calls
            result = real_hash(path)
            calls += 1
            if calls == 1:
                (self.root / "dist/index.html").write_text("changed concurrently\n", encoding="utf-8")
            return result

        with mock.patch.object(audit_module, "sha256_artifact", side_effect=hash_then_change):
            result = audit(self.root, "candidate", manifest_path)
        self.assertIn("artifact changed during audit", result["checks"][-1]["observation"])

    def test_candidate_tail_rereads_source(self) -> None:
        """源码在首次摘要后改变时，尾部复读必须使候选失败。"""
        self.write_content_stage()
        self.write_implementation()
        manifest_path = self.write_candidate("changing-source")
        real_hash = audit_module.sha256_source
        calls = 0

        def hash_then_change(root: Path, artifact_relative: str):
            nonlocal calls
            result = real_hash(root, artifact_relative)
            calls += 1
            if calls == 1:
                (self.root / "index.html").write_text("changed concurrently\n", encoding="utf-8")
            return result

        with mock.patch.object(audit_module, "sha256_source", side_effect=hash_then_change):
            result = audit(self.root, "candidate", manifest_path)
        self.assertIn("source changed during audit", result["checks"][-1]["observation"])

    def test_candidate_tail_rereads_evidence_and_manifest(self) -> None:
        """证据或清单在主体检查后改变时，尾部复读必须使候选失败。"""
        self.write_content_stage()
        self.write_implementation()
        for target, expected in (("evidence", "evidence changed"), ("manifest", "manifest changed")):
            with self.subTest(target=target):
                manifest_path = self.write_candidate(f"changing-{target}")
                real_hash = audit_module.sha256_source
                calls = 0

                def hash_then_change(root: Path, artifact_relative: str):
                    nonlocal calls
                    result = real_hash(root, artifact_relative)
                    calls += 1
                    if calls == 2:
                        path = (manifest_path.parent / "content.txt"
                                if target == "evidence" else manifest_path)
                        path.write_bytes(path.read_bytes() + b"concurrent-change\n")
                    return result

                with mock.patch.object(
                        audit_module, "sha256_source", side_effect=hash_then_change):
                    result = audit(self.root, "candidate", manifest_path)
                self.assertIn(expected, result["checks"][-1]["observation"])

    def test_real_cli_returns_json_and_nonzero_for_unreached_stage(self) -> None:
        """下游真实 CLI 保持 stdout 单一 JSON，并用退出码表达阶段结果。"""
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", "scripts/audit_site.py", "--stage", "content"],
            cwd=self.root, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["status"], "failed")
        self.assertEqual(output["requestedStage"], "content")

    def test_source_harness_cannot_be_audited_as_a_site(self) -> None:
        """源 Harness 自检通过也不能冒充下游网站阶段。"""
        result = audit(SOURCE, "configured")
        self.assertEqual(result["status"], "failed")
        self.assertIn("downstream", result["checks"][-1]["observation"])


if __name__ == "__main__":
    unittest.main()
