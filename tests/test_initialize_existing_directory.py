"""用真实目录验证原地初始化、非空确认和原文件保护。"""

from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / "scripts"))

from initialize_site import initialize, plan_files
from validate_harness import validate


class ExistingDirectoryTests(unittest.TestCase):
    """每个场景只操作临时目录，不删除或修改实际用户项目。"""

    def setUp(self) -> None:
        """目标默认已存在，重现用户自己先创建文件夹的用法。"""
        self.sandbox = tempfile.TemporaryDirectory(prefix="website-existing-dir-test-")
        self.addCleanup(self.sandbox.cleanup)
        self.parent = Path(self.sandbox.name).resolve()
        self.target = self.parent / "用户的网站"
        self.target.mkdir()

    def run_initialize(self, apply: bool = False, *, allow_nonempty: bool = False) -> dict:
        """使用同一明确目标，不增加子目录或替换用户所选路径。"""
        return initialize(SOURCE, self.target, "网站", "site", apply,
                          allow_nonempty=allow_nonempty)

    def snapshot(self) -> dict[str, bytes | None]:
        """保留目录及文件原字节，验证拒绝操作没有偷偷新增或覆盖。"""
        return {p.relative_to(self.target).as_posix(): p.read_bytes() if p.is_file() else None
                for p in self.target.rglob("*")}

    def test_existing_empty_directory_is_reused_without_recreation(self) -> None:
        """空目录预览零写入，应用后目录身份不变且下游自检通过。"""
        before = self.target.stat()
        preview = self.run_initialize()
        self.assertEqual(preview["targetState"], "empty")
        self.assertTrue(preview["canApply"])
        self.assertFalse(preview["requiresConfirmation"])
        self.assertEqual(self.snapshot(), {})
        result = self.run_initialize(True)
        after = self.target.stat()
        self.assertEqual((before.st_dev, before.st_ino), (after.st_dev, after.st_ino))
        self.assertEqual(result["status"], "created")
        self.assertEqual(Path(result["target"]), self.target)
        self.assertEqual(validate(self.target), [])

    def test_nonempty_preview_lists_hidden_entries_and_waits(self) -> None:
        """隐藏文件和空子目录都算已有内容，预览给出确认提示但零写入。"""
        (self.target / ".keep").write_bytes(b"keep")
        (self.target / "pictures").mkdir()
        before = self.snapshot()
        preview = self.run_initialize()
        self.assertEqual(preview["targetState"], "nonempty")
        self.assertEqual(preview["existingEntries"], [".keep", "pictures"])
        self.assertTrue(preview["requiresConfirmation"])
        self.assertFalse(preview["canApply"])
        self.assertEqual(preview["conflicts"], [])
        self.assertEqual(self.snapshot(), before)
        with self.assertRaisesRegex(ValueError, "explicit user confirmation"):
            self.run_initialize(True)
        self.assertEqual(self.snapshot(), before)

    def test_confirmed_nonempty_preserves_content_in_shared_directories(self) -> None:
        """确认后可复用普通资料、隐藏文件及共享目录，原字节全部保留。"""
        (self.target / ".keep").write_bytes(b"\x00existing\xff")
        (self.target / "docs").mkdir()
        (self.target / "docs/user-notes.txt").write_bytes(b"notes")
        (self.target / "assets").mkdir()
        (self.target / "assets/logo.bin").write_bytes(b"\x89image")
        before = self.snapshot()
        preview = self.run_initialize(allow_nonempty=True)
        self.assertTrue(preview["canApply"])
        self.assertFalse(preview["requiresConfirmation"])
        result = self.run_initialize(True, allow_nonempty=True)
        self.assertEqual(result["status"], "created")
        after = self.snapshot()
        for relative, original in before.items():
            self.assertEqual(after[relative], original)
        self.assertEqual(validate(self.target), [])

    def test_existing_git_metadata_and_ignore_file_are_preserved_without_git_status(self) -> None:
        """目标的 Git 文件/目录和忽略配置不被读写，仍按非空目录确认。"""
        for as_directory in (False, True):
            with self.subTest(directory=as_directory):
                target = self.parent / ("git-directory" if as_directory else "git-file")
                target.mkdir()
                metadata = target / ".git"
                if as_directory:
                    metadata.mkdir()
                    saved = metadata / "config"
                else:
                    saved = metadata
                saved.write_bytes(b"existing user metadata\\n")
                (target / ".gitignore").write_bytes(b"user-private-files/\\n")
                originals = {item.relative_to(target): item.read_bytes()
                             for item in target.rglob("*") if item.is_file()}
                preview = initialize(SOURCE, target, "Site", "site", False)
                self.assertTrue(preview["requiresConfirmation"])
                self.assertEqual(preview["conflicts"], [])
                self.assertNotIn("git", preview)
                with self.assertRaisesRegex(ValueError, "explicit user confirmation"):
                    initialize(SOURCE, target, "Site", "site", True)
                self.assertEqual({item.relative_to(target): item.read_bytes()
                                  for item in target.rglob("*") if item.is_file()}, originals)
                result = initialize(SOURCE, target, "Site", "site", True, allow_nonempty=True)
                self.assertNotIn("git", result)
                self.assertNotIn(".gitignore", result["files"])
                for relative, original in originals.items():
                    self.assertEqual((target / relative).read_bytes(), original)
                self.assertEqual(validate(target), [])

    def test_empty_target_under_parent_git_directory_is_reused(self) -> None:
        """上级 Git 目录不改变空目标的目录身份或引入非空确认。"""
        metadata = self.parent / ".git"
        metadata.mkdir()
        (metadata / "config").write_bytes(b"user metadata")
        identity = self.target.stat()
        preview = self.run_initialize()
        self.assertEqual(preview["targetState"], "empty")
        self.assertTrue(preview["canApply"])
        self.assertFalse(preview["requiresConfirmation"])
        self.run_initialize(True)
        final = self.target.stat()
        self.assertEqual((identity.st_dev, identity.st_ino), (final.st_dev, final.st_ino))
        self.assertEqual((metadata / "config").read_bytes(), b"user metadata")
        self.assertEqual(validate(self.target), [])

    def test_conflicting_paths_fail_before_any_write_even_after_confirmation(self) -> None:
        """文件重名、路径类型冲突及源专用文件均提前列出，不产生半套工程。"""
        for relative, directory in (("README.md", False), ("README.md", True), ("docs", False),
                                    ("docs/SEO.md", False),
                                    ("scripts/initialize_site.py", False),
                                    ("tests/test_initialize_existing_directory.py", False)):
            with self.subTest(relative=relative, directory=directory):
                target = self.parent / f"conflict-{len(list(self.parent.iterdir()))}"
                target.mkdir()
                path = target / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                if directory:
                    path.mkdir()
                else:
                    path.write_bytes(b"original")
                original_target = self.target
                self.target = target
                try:
                    before = self.snapshot()
                    preview = self.run_initialize(allow_nonempty=True)
                    self.assertIn(relative, preview["conflicts"])
                    self.assertFalse(preview["canApply"])
                    with self.assertRaisesRegex(ValueError, "conflicting paths"):
                        self.run_initialize(True, allow_nonempty=True)
                    self.assertEqual(self.snapshot(), before)
                finally:
                    self.target = original_target

    def test_target_file_is_rejected_without_modification(self) -> None:
        """同路径普通文件不是可用文件夹，允许非空也不能替换它。"""
        target = self.parent / "selected-file"
        target.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError, "not an existing file"):
            initialize(SOURCE, target, "Site", "site", True, allow_nonempty=True)
        self.assertEqual(target.read_bytes(), b"original")

    def test_target_becoming_nonempty_after_preview_requires_confirmation(self) -> None:
        """预览通过后新增资料，执行必须重新识别非空而不沿用原结论。"""
        self.assertTrue(self.run_initialize()["canApply"])
        (self.target / "new-notes.txt").write_bytes(b"new")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "explicit user confirmation"):
            self.run_initialize(True)
        self.assertEqual(self.snapshot(), before)

    def test_new_conflict_after_confirmed_preview_is_not_overwritten(self) -> None:
        """已确认使用非空目录也不能授权覆盖后来出现的同名文件。"""
        (self.target / "notes.txt").write_bytes(b"notes")
        self.assertTrue(self.run_initialize(allow_nonempty=True)["canApply"])
        (self.target / "harness.json").write_bytes(b"user configuration")
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "conflicting paths"):
            self.run_initialize(True, allow_nonempty=True)
        self.assertEqual(self.snapshot(), before)

    def test_directory_changes_while_planning_are_rechecked(self) -> None:
        """内存计划期间目录变为非空，实际写入前仍检查使用确认。"""
        def add_user_file(*args, **kwargs):
            """模拟源预检期间用户添加资料，不替换生产写入逻辑。"""
            result = plan_files(*args, **kwargs)
            (self.target / "new-notes.txt").write_bytes(b"new")
            return result

        with patch("initialize_site.plan_files", side_effect=add_user_file):
            with self.assertRaisesRegex(ValueError, "explicit user confirmation"):
                self.run_initialize(True)
        self.assertEqual(self.snapshot(), {"new-notes.txt": b"new"})

    def test_confirmed_nonempty_keeps_source_and_parent_harness_boundaries(self) -> None:
        """允许非空不允许在源内、包含源的父级或另一个 Harness 项目中创建。"""
        for target in (SOURCE, SOURCE.parent):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "source Harness"):
                initialize(SOURCE, target, "Site", "site", True, allow_nonempty=True)
        (self.parent / "harness.json").write_text(
            '{"schemaVersion":1,"kind":"harness","initialized":false}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "another Harness project"):
            self.run_initialize(True, allow_nonempty=True)
        self.assertEqual(self.snapshot(), {})

    def test_planned_parent_symlink_cannot_redirect_confirmed_writes(self) -> None:
        """非空确认不能允许 docs 链接把工程写入目标以外的目录。"""
        real = self.parent / "outside"
        real.mkdir()
        try:
            (self.target / "docs").symlink_to(real, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"host does not permit symlink creation: {exc}")
        with self.assertRaisesRegex(ValueError, "linked or reparse"):
            self.run_initialize(True, allow_nonempty=True)
        self.assertEqual(list(real.iterdir()), [])
        self.assertEqual([p.name for p in self.target.iterdir()], ["docs"])

    def test_cli_requires_explicit_nonempty_flag_and_then_preserves_files(self) -> None:
        """实际 CLI 先给出只读预览，再拒绝未确认执行，确认参数只授权新增。"""
        (self.target / "notes.txt").write_bytes(b"notes")
        command = [sys.executable, "-X", "utf8", "-B", str(SOURCE / "scripts/initialize_site.py"),
                   "--target", str(self.target), "--name", "网站", "--slug", "site"]
        preview = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertTrue(json.loads(preview.stdout)["requiresConfirmation"])
        rejected = subprocess.run(command + ["--apply"], capture_output=True, text=True,
                                  encoding="utf-8", check=False)
        self.assertEqual(rejected.returncode, 1)
        self.assertEqual(self.snapshot(), {"notes.txt": b"notes"})
        accepted = subprocess.run(command + ["--allow-nonempty", "--apply"], capture_output=True,
                                  text=True, encoding="utf-8", check=False)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout)["status"], "created")
        self.assertEqual((self.target / "notes.txt").read_bytes(), b"notes")
        self.assertEqual(validate(self.target), [])


if __name__ == "__main__":
    unittest.main()
