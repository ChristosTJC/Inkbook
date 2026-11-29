"""Connect an independent course folder and use the installed instructions without MCP."""
import codecs
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from inkbook.connect import PROJECT_END, PROJECT_START, connect_project
from inkbook.store import ROOT, Vault


class ProjectConnectionTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory(prefix="ip-")
        self.addCleanup(base.cleanup)
        self.project = Path(base.name) / "模电 课堂's"
        self.project.mkdir()
        self.vault = Vault(Path(base.name) / "我的笔记")

    def configure(self, **kwargs):
        with redirect_stdout(io.StringIO()) as stream:
            connect_project(self.vault, self.project, **kwargs)
        return stream.getvalue()

    def test_preserve_original_and_update_only_one_marker(self):
        path = self.project / "AGENTS.md"
        original = codecs.BOM_UTF8 + "# 模拟电路\r\n保留教师要求。".encode()
        path.write_bytes(original)
        result = json.loads(self.configure(course="模拟电路"))
        self.assertEqual(result["status"], "connected")
        self.assertEqual(Path(result["instructions"]), path)
        once = path.read_bytes()
        self.assertTrue(once.startswith(original + b"\r\n\r\n"))
        self.assertNotIn(b"\n", once.replace(b"\r\n", b""))
        self.assertEqual(json.loads(self.configure(course="模拟电路"))["status"], "already_connected")
        self.assertEqual(path.read_bytes(), once)
        tail = "\r\n后续手写的项目规则\r\n".encode()
        path.write_bytes(once.replace(PROJECT_START.encode(), PROJECT_START.upper().encode()) + tail)
        self.configure(course="电子实验")
        changed = path.read_bytes()
        self.assertTrue(changed.startswith(original))
        self.assertTrue(changed.endswith(tail))
        self.assertEqual(changed.count(PROJECT_START.encode()), 1)
        self.assertIn("电子实验".encode(), changed)
        self.assertNotIn('默认课程为 "模拟电路"'.encode(), changed)

    def test_precedence_preview_and_corrupt_marker(self):
        regular = self.project / "AGENTS.md"
        override = self.project / "AGENTS.override.md"
        regular.write_text("院系原有规则", encoding="utf-8")
        override.write_text("课程例外规则", encoding="utf-8")
        preview = self.configure(course="模拟电路", show=True)
        self.assertIn("做个笔记", preview)
        self.assertNotIn(PROJECT_START, override.read_text(encoding="utf-8"))
        self.assertEqual(Path(json.loads(self.configure())["instructions"]), override)
        self.assertEqual(regular.read_text(encoding="utf-8"), "院系原有规则")
        broken = (PROJECT_END + "\n手写的未完成指令").encode()
        override.write_bytes(broken)
        with self.assertRaisesRegex(ValueError, "标记"):
            self.configure()
        self.assertEqual(override.read_bytes(), broken)

    def test_canonical_vault_and_receipt_from_external_directory(self):
        cmd = [sys.executable, "-X", "utf8", str(ROOT / "notebook.py"), "--vault", str(self.vault.root),
               "connect", "--project", ".", "--course", "模拟电路"]
        setup = subprocess.run(cmd, cwd=self.project, check=True, capture_output=True, timeout=20)
        guide = Path(json.loads(setup.stdout)["instructions"]).read_text(encoding="utf-8")
        client = guide.split("~~~python\n", 1)[1].split("\n~~~", 1)[0]
        env = {**os.environ, "INKBOOK_PREVIEW":"file", "INKBOOK_TEXTBOOK_OFFLINE":"1"}
        def run(code):
            subprocess.run([sys.executable, "-X", "utf8", "-"], cwd=self.project, env=env,
                           input=(client + "\n" + code).encode(), check=True, capture_output=True, timeout=40)

        run("""
assert inkbook('notebooks', {}) == []
assert inkbook('search', {'query':'习题 5.2.1'}) == []
receipt = inkbook('create', {'course':'模拟电路','chapter':'复习笔记','title':'习题 5.2.1',
                             'blocks':[{'key':'base-current','text':'小信号模型中基极电流随输入电压变化。'}]}, viewer=True)
assert receipt['note_id'] and receipt['url'].startswith('file:')
note = inkbook('read', {'note_id':receipt['note_id']})
assert note['blocks'][0]['id'] in receipt['added']
""")
        run("""
hit = inkbook('search', {'notebook':'模拟电路','query':'小信号模型中基极电流'})[0]
note = inkbook('read', {'note_id':hit['id']})
assert note['chapter'] == '复习笔记'
assert len(note['blocks']) == 1
""")
        self.assertEqual(len(self.vault.all()), 1)
        self.assertFalse((self.project / "notebooks").exists())
        self.assertEqual(list(self.project.glob("*.md")), [self.project / "AGENTS.md"])

    def test_optional_global_connection_runs_after_project_and_preserves_partial_success(self):
        from notebook import main
        command = ["notebook.py", "--vault", str(self.vault.root), "connect", "--project", str(self.project),
                   "--course", "模拟电路", "--with-mcp"]
        path = self.project / "AGENTS.md"
        with patch.object(sys, "argv", command+["--show"]), redirect_stdout(io.StringIO()) as shown, \
                patch("inkbook.connect.codex_cli", side_effect=AssertionError("不应访问用户配置")):
            main()
        self.assertIn(PROJECT_START, shown.getvalue())
        self.assertIn("[mcp_servers.inkbook]", shown.getvalue())
        self.assertFalse(path.exists())
        with patch.object(sys,"argv",command), redirect_stdout(io.StringIO()), \
                patch("inkbook.connect.connect_codex",side_effect=ValueError("测试写入受限")) as register:
            with self.assertRaisesRegex(ValueError,"指令已就绪。用户级 MCP 注册失败"):
                main()
        self.assertEqual(register.call_count,1)
        saved = path.read_bytes()
        self.assertIn(PROJECT_START.encode(), saved)
        with patch.object(sys,"argv",command), redirect_stdout(io.StringIO()), \
                patch("inkbook.connect.connect_codex") as second:
            main()
        self.assertEqual(second.call_count,1)
        self.assertEqual(second.call_args.args[0].root,self.vault.root)
        self.assertEqual(path.read_bytes(),saved)


if __name__ == "__main__":
    unittest.main()
