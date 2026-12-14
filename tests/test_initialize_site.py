"""用真实临时目录验证初始化的隔离、可搬移性和失败保护。"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from initialize_site import initialize, initialization_questionnaire
from harness_files import COMMON_FILES, SOURCE_ONLY_FILES, required_files
from validate_harness import validate


class InitializationTests(unittest.TestCase):
    """每个场景使用独立目录，不改动用户工程或依赖实际网络。"""

    def setUp(self) -> None:
        """建立临时父目录，使目标始终是新路径。"""
        self.sandbox = tempfile.TemporaryDirectory(prefix="marketing-harness-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.parent = Path(self.sandbox.name).resolve()
        self.target = self.parent / "site with spaces"
        self.profile = {"schemaVersion": 3, "status": "draft", "siteType": "product", "pageStructure": "single-page", "method": "plain-static",
                        "defaultLanguage": "zh-CN", "multilingual": False}

    def create_project(self) -> dict:
        """通过实际初始化函数创建用于独立检查的终端目录。"""
        return initialize(SOURCE, self.target, "品牌网站", "brand-site", True, profile=self.profile)

    def copy_source(self) -> Path:
        """复制小型工程模板用于损坏场景，隔离原始源文件。"""
        copied = self.parent / "source"
        shutil.copytree(SOURCE, copied, ignore=shutil.ignore_patterns("__pycache__"))
        return copied

    def test_questionnaire_cli_waits_without_creating_files(self) -> None:
        """无参数或显式提问只返回固定两项及填写示例，不猜名称创建目录。"""
        for arguments in ([], ["--questionnaire"]):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"), *arguments],
                    cwd=self.parent, capture_output=True, text=True, encoding="utf-8", check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), initialization_questionnaire(SOURCE))
                self.assertIn("1. 网站名称（必填）", result.stdout)
                self.assertIn("2. 存储目录（可选）", result.stdout)
                self.assertIn("网站名称：我的网站\n存储目录：自动安排", result.stdout)
                self.assertNotIn("3.", result.stdout)
                self.assertNotIn("业务", result.stdout)
                self.assertEqual(list(self.parent.iterdir()), [])

    def test_missing_name_cannot_apply_even_with_target(self) -> None:
        """用户只给目录时必须等待名称，执行参数不足也不得写入。"""
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"),
             "--target", str(self.target), "--slug", "site", "--apply"],
            cwd=self.parent, capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("--name", result.stderr)
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_questionnaire_rejects_creation_arguments(self) -> None:
        """提问入口拒绝混合执行参数，不能在展示问题时意外创建项目。"""
        for arguments in (["--apply"], ["--allow-nonempty"], ["--name", "Site"], ["--target", str(self.target)],
                          ["--slug", "site"], ["--profile", str(self.parent / "missing.json")]):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"),
                     "--questionnaire", *arguments],
                    cwd=self.parent, capture_output=True, text=True, encoding="utf-8", check=False,
                )
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("cannot be combined", result.stderr)
                self.assertEqual(list(self.parent.iterdir()), [])

    def test_broken_questionnaire_fails_without_fallback(self) -> None:
        """标准块缺失、重复或为空时报告错误，防止默默退回自由提问。"""
        copied = self.copy_source()
        form = copied / "templates/initialization-form.md"
        original = form.read_text(encoding="utf-8")
        marker = "<!-- harness-initialization-questionnaire:v1 -->"
        for content in (original.replace(marker, ""), original + "\n" + original,
                        marker + "\n\x60\x60\x60text\n\n\x60\x60\x60"):
            with self.subTest(content=content[:80]):
                form.write_text(content, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "one nonempty questionnaire block"):
                    initialization_questionnaire(copied)
                self.assertFalse(self.target.exists())

    def test_preview_performs_no_writes(self) -> None:
        """预览给出精确清单，但目标及其文件均不出现。"""
        result = initialize(SOURCE, self.target, "品牌网站", "brand-site", False, profile=self.profile)
        self.assertEqual(result["status"], "preview")
        self.assertGreater(result["fileCount"], 20)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_project_is_portable_and_has_no_initializer(self) -> None:
        """真实创建并搬移后仍可独立自检，且没有源的初始化能力。"""
        self.create_project()
        moved = self.parent / "moved"
        self.target.rename(moved)
        result = subprocess.run(
            [sys.executable, "-B", "scripts/validate_harness.py"], cwd=moved,
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((moved / "scripts/initialize_site.py").exists())
        self.assertFalse((moved / ".agents/skills/website-initialize").exists())
        for relative in ("docs/MAINTENANCE.md", "templates/content-update.md",
                         ".agents/skills/website-update-content/SKILL.md"):
            self.assertEqual((moved / relative).read_bytes(), (SOURCE / relative).read_bytes())
        self.assertFalse((moved / ".git").exists())
        self.assertFalse((moved / "package.json").exists())
        self.assertFalse((moved / "docs/site").exists())
        self.assertEqual(json.loads((moved / "harness.json").read_text(encoding="utf-8"))["kind"], "project")
        analytics = json.loads((moved / ".harness/analytics.json").read_text(encoding="utf-8"))
        self.assertFalse(analytics["enabled"])

    def test_lock_records_actual_installed_bytes(self) -> None:
        """所有受管文件的安装摘要与真实字节相符，来源许可保留原字节。"""
        self.create_project()
        lock = json.loads((self.target / ".harness/upstream-lock.json").read_text(encoding="utf-8"))
        for relative, entry in lock["files"].items():
            self.assertEqual(entry["installedSha256"], hashlib.sha256((self.target / relative).read_bytes()).hexdigest())
            self.assertEqual(entry["sourceSha256"], hashlib.sha256((SOURCE / entry["sourcePath"]).read_bytes()).hexdigest())
        for relative in ("LICENSE.zh-CN.md", "LICENSE.en.md"):
            self.assertEqual((SOURCE / relative).read_bytes(), (self.target / relative).read_bytes())

    def test_bifang_member_routes_without_a_nested_agent_policy(self) -> None:
        """门户模式只更换站点路由文件，独立站仍保留自己的 AGENTS.md。"""
        standalone = self.parent / "standalone"
        initialize(SOURCE, standalone, "站点", "standalone", True)
        self.assertIn("](AGENTS.md)", (standalone / "README.md").read_text(encoding="utf-8"))
        initialize(SOURCE, self.target, "门户", "portal", True, bifang_member=True)
        self.assertFalse((self.target / "AGENTS.md").exists())
        self.assertIn("](WEBSITE.md)", (self.target / "README.md").read_text(encoding="utf-8"))
        lock = json.loads((self.target / ".harness/upstream-lock.json").read_bytes())
        entry = lock["files"]["WEBSITE.md"]
        self.assertEqual(entry["sourcePath"], "templates/project-agents.txt")
        routing = self.target / "WEBSITE.md"
        self.assertEqual(entry["installedSha256"], hashlib.sha256(routing.read_bytes()).hexdigest())
        routing.write_text("# Missing skills", encoding="utf-8")
        self.assertTrue(any("website-verify" in error for error in validate(self.target)))

    def test_existing_target_is_preserved(self) -> None:
        """已有目录及其用户文件不可被覆盖，即使名称与新项目相同。"""
        self.target.mkdir()
        marker = self.target / "README.md"
        marker.write_text("user work", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "nonempty target requires explicit user confirmation"):
            self.create_project()
        self.assertEqual(marker.read_text(encoding="utf-8"), "user work")
        self.assertEqual(list(self.target.iterdir()), [marker])

    def test_relative_and_source_nested_targets_are_rejected(self) -> None:
        """拒绝相对路径和模板内部目标，在失败前不写入。"""
        for target in (Path("relative-site"), SOURCE / "must-not-exist"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                initialize(SOURCE, target, "Site", "site", True, profile=self.profile)
            self.assertFalse(target.exists())

    def test_missing_parent_is_not_created(self) -> None:
        """父目录缺失时不隐式创建一串目录。"""
        target = self.parent / "missing" / "site"
        with self.assertRaisesRegex(ValueError, "parent must already exist"):
            initialize(SOURCE, target, "Site", "site", True, profile=self.profile)
        self.assertFalse((self.parent / "missing").exists())

    def test_parent_git_file_or_directory_does_not_block_a_new_project(self) -> None:
        """上级的 Git 文件或目录只作为用户资料保留，不参与建站门禁。"""
        for as_directory in (False, True):
            with self.subTest(directory=as_directory):
                parent = self.parent / ("git-directory" if as_directory else "git-file")
                parent.mkdir()
                metadata = parent / ".git"
                if as_directory:
                    metadata.mkdir()
                    saved = metadata / "config"
                else:
                    saved = metadata
                original = b"gitdir: user-owned-location\\n"
                saved.write_bytes(original)
                target = parent / "website"
                preview = initialize(SOURCE, target, "Site", "site", False)
                self.assertTrue(preview["canApply"])
                self.assertNotIn("git", preview)
                self.assertFalse(target.exists())
                result = initialize(SOURCE, target, "Site", "site", True)
                self.assertEqual(result["status"], "created")
                self.assertNotIn("git", result)
                self.assertEqual(saved.read_bytes(), original)
                self.assertEqual(validate(target), [])

    def test_parent_harness_project_still_blocks_nested_initialization(self) -> None:
        """去掉 Git 门禁仍禁止把另一个 Harness 根当作新网站容器。"""
        (self.parent / "harness.json").write_text(
            '{"schemaVersion":1,"kind":"project","initialized":true}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "another Harness project"):
            self.create_project()
        self.assertFalse(self.target.exists())

    def test_gitignore_is_source_owned_but_optional_and_unmanaged_in_project(self) -> None:
        """源清单保留自己的忽略文件，新项目不复制且锁文件不认领它。"""
        result = self.create_project()
        self.assertNotIn("git", result)
        self.assertNotIn(".gitignore", result["files"])
        self.assertFalse((self.target / ".gitignore").exists())
        self.assertIn(".gitignore", required_files("harness"))
        self.assertNotIn(".gitignore", required_files("project"))
        self.assertNotIn(".gitignore", COMMON_FILES)
        self.assertNotIn(".gitignore", SOURCE_ONLY_FILES)
        lock = json.loads((self.target / ".harness/upstream-lock.json").read_bytes())
        self.assertNotIn(".gitignore", lock["files"])
        self.assertEqual(validate(self.target), [])

    def test_invalid_identity_does_not_write(self) -> None:
        """控制字符、空名称和非法标识均在任何文件写入前拒绝。"""
        for name, slug in (("", "site"), ("x\ny", "site"), ("Site", "../escape"), ("Site", "UpperCase")):
            with self.subTest(name=name, slug=slug), self.assertRaises(ValueError):
                initialize(SOURCE, self.target, name, slug, True, profile=self.profile)
        self.assertFalse(self.target.exists())

    def test_broken_source_is_rejected_before_write(self) -> None:
        """缺少工程文件时预检失败，不能创建半套项目。"""
        copied = self.copy_source()
        (copied / "docs/SEO.md").unlink()
        with self.assertRaisesRegex(ValueError, "invalid source"):
            initialize(copied, self.target, "Site", "site", True, profile=self.profile)
        self.assertFalse(self.target.exists())

    def test_unsupported_metadata_is_rejected(self) -> None:
        """错误的元数据结构返回可理解失败而不是跳过检查。"""
        copied = self.copy_source()
        (copied / "harness.json").write_text("[]", encoding="utf-8")
        self.assertTrue(validate(copied))
        with self.assertRaises(ValueError):
            initialize(copied, self.target, "Site", "site", True, profile=self.profile)
        self.assertFalse(self.target.exists())

    def test_broken_document_link_is_detected(self) -> None:
        """受管文档的实际断链会导致自检失败。"""
        self.create_project()
        path = self.target / "docs/SEO.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n[missing](not-present.md)\n", encoding="utf-8")
        self.assertTrue(any("not-present.md" in error for error in validate(self.target)))

    def test_invalid_role_type_returns_validation_error(self) -> None:
        """非法角色类型必须作为校验错误返回，避免未处理的类型异常。"""
        copied = self.copy_source()
        path = copied / "harness.json"
        metadata = json.loads(path.read_text(encoding="utf-8"))
        metadata["kind"] = []
        path.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertTrue(any("schemaVersion or kind" in error for error in validate(copied)))

    def test_boolean_schema_versions_are_rejected(self) -> None:
        """JSON true 不得冒充 Harness 或来源锁的整数 schema 版本。"""
        copied = self.copy_source()
        metadata_path = copied / "harness.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        metadata["schemaVersion"] = True
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
        self.assertTrue(any("schemaVersion or kind" in error for error in validate(copied)))

        self.create_project()
        lock_path = self.target / ".harness/upstream-lock.json"
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        lock["schemaVersion"] = True
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        self.assertTrue(any("lock schema" in error for error in validate(self.target)))

    def test_lock_source_path_cannot_escape_inventory(self) -> None:
        """来源锁不允许篡改为清单外路径，以免升级时误读其他文件。"""
        self.create_project()
        path = self.target / ".harness/upstream-lock.json"
        lock = json.loads(path.read_text(encoding="utf-8"))
        lock["files"]["README.md"]["sourcePath"] = "../../unrelated"
        path.write_text(json.dumps(lock), encoding="utf-8")
        self.assertTrue(any("unexpected sourcePath" in error for error in validate(self.target)))

    def test_restored_initializer_is_rejected(self) -> None:
        """终端项目恢复源初始化脚本时会被工程检查拒绝。"""
        self.create_project()
        (self.target / "scripts/initialize_site.py").write_text("# unexpected", encoding="utf-8")
        self.assertTrue(any("source-only" in error for error in validate(self.target)))

    def test_unlisted_files_are_never_copied(self) -> None:
        """源中额外的业务与秘密文件不进入固定复制清单。"""
        copied = self.copy_source()
        (copied / ".env").write_text("FAKE_SECRET=test-only", encoding="utf-8")
        (copied / "unrelated.txt").write_text("not managed", encoding="utf-8")
        initialize(copied, self.target, "Site", "site", True, profile=self.profile)
        self.assertFalse((self.target / ".env").exists())
        self.assertFalse((self.target / "unrelated.txt").exists())

    def test_symlink_parent_is_rejected(self) -> None:
        """支持符号链接的宿主上，链接父目录不能引导写入另一个位置。"""
        real = self.parent / "real"
        real.mkdir()
        linked = self.parent / "linked"
        try:
            linked.symlink_to(real, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"host does not permit symlink creation: {exc}")
        with self.assertRaisesRegex(ValueError, "linked or reparse"):
            initialize(SOURCE, linked / "site", "Site", "site", True, profile=self.profile)
        self.assertEqual(list(real.iterdir()), [])

    def test_cli_creates_project_with_structured_result(self) -> None:
        """通过实际命令行处理空格路径与中文名称，输出结构化成功结果。"""
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"),
             "--target", str(self.target), "--name", "品牌网站", "--slug", "brand-site", "--apply"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "created")
        self.assertIsNone(json.loads(result.stdout)["siteProfile"]["method"])
        profile = json.loads((self.target / ".harness/site-profile.json").read_text(encoding="utf-8"))
        self.assertEqual(profile["languages"], [])
        self.assertEqual(profile["siteType"], "marketing")
        self.assertEqual(profile["status"], "draft")
        self.assertIsNone(profile["pageStructure"])
        self.assertIsNone(profile["multilingual"])
        self.assertEqual(validate(self.target), [])

    def test_bad_profile_fails_before_target_creation(self) -> None:
        """矛盾的多语言配置必须在创建目标之前失败。"""
        self.profile.update(multilingual=True, languages=["zh-CN", "ZH-cn"])
        with self.assertRaisesRegex(ValueError, "duplicates"):
            self.create_project()
        self.assertFalse(self.target.exists())

    def test_cli_preview_needs_no_site_configuration(self) -> None:
        """基础预览无需提前选择技术、语言或模板，且没有目标写入。"""
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"),
             "--target", str(self.target), "--name", "Site", "--slug", "site"],
            capture_output=True, text=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["siteProfile"]["siteType"], "marketing")
        self.assertFalse(self.target.exists())

    def test_legacy_profile_fails_without_guessing_type(self) -> None:
        """旧配置未明确类型和结构时零写入，并提示显式迁移。"""
        self.profile["schemaVersion"] = 1
        self.profile.pop("siteType")
        self.profile.pop("pageStructure")
        with self.assertRaisesRegex(ValueError, "schemaVersion 3"):
            self.create_project()
        self.assertFalse(self.target.exists())

    def test_default_draft_copies_five_templates_without_creating_content(self) -> None:
        """默认草稿携带五个真实基础模板，但不预写用户正文或页面。"""
        result = initialize(SOURCE, self.target, "Site", "site", True)
        self.assertEqual(result["siteProfile"]["siteType"], "marketing")
        self.assertIsNone(result["siteProfile"]["templateId"])
        self.assertEqual(len(list((self.target / "templates/content-structures").glob("*.md"))), 5)
        self.assertTrue((self.target / "docs/PAGE_CATALOG.md").is_file())
        self.assertIn("移动端菜单", (self.target / "docs/DESIGN_STANDARDS.md").read_text(encoding="utf-8"))
        self.assertFalse((self.target / "docs/site").exists())
        self.assertEqual(result["websiteRuntime"], "not-created")
        self.assertEqual(validate(self.target), [])

    def test_configured_profile_is_not_accepted_during_initialization(self) -> None:
        """完整配置必须在下游选择，源初始化不能提前确认内容模板。"""
        self.profile.update(status="configured")
        with self.assertRaisesRegex(ValueError, "draft choices only"):
            self.create_project()
        self.assertFalse(self.target.exists())

    def test_changed_profile_is_validated_but_not_upstream_owned(self) -> None:
        """合法项目选型变化不成为上游覆盖文件，非法修改仍被自检发现。"""
        self.create_project()
        path = self.target / ".harness/site-profile.json"
        profile = json.loads(path.read_text(encoding="utf-8"))
        profile["method"] = "hugo"
        path.write_text(json.dumps(profile), encoding="utf-8")
        self.assertEqual(validate(self.target), [])
        lock = json.loads((self.target / ".harness/upstream-lock.json").read_text(encoding="utf-8"))
        self.assertNotIn(".harness/site-profile.json", lock["files"])
        self.assertNotIn(".harness/analytics.json", lock["files"])
        profile["languages"].append("en")
        path.write_text(json.dumps(profile), encoding="utf-8")
        self.assertTrue(any("language count" in error for error in validate(self.target)))


if __name__ == "__main__":
    unittest.main()
