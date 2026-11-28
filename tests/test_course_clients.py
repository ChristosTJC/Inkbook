"""Regression cases from the university student workflows, using real on-disk notes."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from inkbook.preview import save_preview
from inkbook.store import ROOT, Vault


class CourseClientTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.vault = Vault(self.directory.name)

    def test_course_scope_in_cli_stdin(self):
        self.vault.create("大学英语", "写作", "结构", [{"text": "段落的主题句"}])
        self.vault.create("艺术史", "构图", "结构", [{"text": "视线如何移动"}])

        def run(raw):
            return subprocess.run(
                [sys.executable, "-X", "utf8", str(ROOT / "notebook.py"),
                 "--vault", self.directory.name, "call", "catalog"],
                input=raw, encoding="utf-8", capture_output=True, timeout=20,
            )

        scoped = run(json.dumps({"notebook": "艺术史"}, ensure_ascii=False))
        self.assertEqual(scoped.returncode, 0, scoped.stderr)
        self.assertEqual([n["course"] for n in json.loads(scoped.stdout)], ["艺术史"])
        self.assertNotEqual(run('{"notebook":"尚未建立的课程"}').returncode, 0)
        self.assertEqual(len(json.loads(run("").stdout)), 2)

    def test_existing_file_links_follow_creation_changes_and_move(self):
        v = self.vault
        old = v.create_notebook("电影学")
        new = v.create_notebook("艺术史")
        old_page = Path(save_preview(v, old)["preview_file"])
        new_page = Path(save_preview(v, new)["preview_file"])
        self.assertIn("0 篇笔记", old_page.read_text(encoding="utf-8"))

        note = v.create("电影学", "课堂", "观察与构图", [{"text": "视线落点"}])
        note_file = old_page.parent / (note["note_id"] + ".html")
        self.assertIn("观察与构图", old_page.read_text(encoding="utf-8"))
        self.assertTrue(note_file.is_file())

        other_session = Vault(self.directory.name)
        edited = other_session.edit(note["note_id"], note["version"], note["added"][0], {"text": "前景引导视线"})
        self.assertIn("前景引导视线", note_file.read_text(encoding="utf-8"))
        other_session.move_note(note["note_id"], edited["version"], new["id"], "图像分析")
        self.assertIn("0 篇笔记", old_page.read_text(encoding="utf-8"))
        target = new_page.read_text(encoding="utf-8")
        self.assertIn("图像分析", target)
        self.assertIn(note_file.name, target)
        self.assertIn("艺术史", note_file.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
