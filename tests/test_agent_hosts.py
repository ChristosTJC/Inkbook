"""Host setup and cross-client recording without a model or API key."""
import asyncio
import codecs
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml
from mcp import ClientSession, StdioServerParameters, stdio_client

try:
    import tomllib
except ImportError:
    import tomli as tomllib

from inkbook.connect import connect_client, stdio_server
from inkbook.host_config import deepseek_patch, merge_deepseek
from inkbook.store import ROOT, Vault


class AgentHostTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.vault = Vault(self.base / "课程 笔记's", 19875)

    def config(self, client):
        command = [sys.executable, str(ROOT / "notebook.py"), "--vault", str(self.vault.root),
                   "--port", str(self.vault.port), "connect", "--client", client, "--show"]
        return subprocess.check_output(command, cwd=self.base, encoding="utf-8", timeout=20)

    def test_client_outputs_are_usable_from_another_directory(self):
        launch = stdio_server(self.vault)
        self.assertEqual(json.loads(self.config("generic")), {"mcpServers": {"inkbook": launch}})
        settings = json.loads(self.config("opencode"))["mcp"]["servers"]["inkbook"]
        self.assertEqual(settings["command"], [launch["command"], *launch["args"]])
        v1 = json.loads(self.config("opencode-v1"))["mcp"]["inkbook"]
        self.assertEqual(v1, {"type": "local", "command": settings["command"]})
        for host in ("codex", "chatgpt-work"):
            self.assertEqual(tomllib.loads(self.config(host))["mcp_servers"]["inkbook"], launch)
        config = yaml.safe_load(self.config("deepseek-harness"))[0]["insert"][0]["config"]
        self.assertEqual(config, {"serverName": "inkbook", "transport": "stdio", **launch})
        self.assertFalse(self.vault.root.exists())

    def test_deepseek_merges_existing_patches_and_rejects_name_conflict(self):
        file = self.base / "cordis.patch.yml"
        original = codecs.BOM_UTF8 + (
            "# 自定义工具\r\n- insert:\r\n    - id: example\r\n"
            "      config: {port: !!js process.env.PORT}\r\n...\r\n").encode()
        file.write_bytes(original)
        with patch.dict(os.environ, {"DSH_HOME": str(self.base)}), redirect_stdout(io.StringIO()):
            connect_client(self.vault, "deepseek-harness", show=True)
            self.assertEqual(file.read_bytes(), original)
            connect_client(self.vault, "deepseek-harness")
            once = file.read_bytes()
            self.assertTrue(once.startswith(original.split(b"...")[0]))
            self.assertTrue(once.endswith(b"...\r\n"))
            self.assertNotIn(b"\n", once.replace(b"\r\n", b""))
            connect_client(self.vault, "deepseek-harness")
            self.assertEqual(file.read_bytes(), once)
            with self.assertRaisesRegex(ValueError, "不同的 inkbook"):
                connect_client(Vault(self.base / "another"), "deepseek-harness")
            self.assertEqual(file.read_bytes(), once)
            file.write_bytes(b"- insert: [")
            with self.assertRaises(ValueError):
                connect_client(self.vault, "deepseek-harness")
            self.assertEqual(file.read_bytes(), b"- insert: [")

    def test_deepseek_accepts_empty_and_flow_style_profiles(self):
        snippet = deepseek_patch(stdio_server(self.vault))
        extra, = yaml.safe_load(snippet)
        for before in ("", "# my profile", "[] # keep\n", "---\n[]\n...\n",
                       "[{set: example}, # existing\n]\n", "  - set: example\n"):
            with self.subTest(before=before):
                merged = merge_deepseek(before.encode(), snippet)
                self.assertEqual(yaml.safe_load(merged), [*(yaml.safe_load(before) or []), extra])
                self.assertEqual(merge_deepseek(merged, snippet), merged)

    def test_desktop_registration_without_codex_executable(self):
        settings = self.base / ".codex" / "config.toml"
        settings.parent.mkdir()
        original = b'# my workspace\r\n[mcp_servers.other]\r\ncommand = "example"\r\n'
        settings.write_bytes(original)
        with patch("inkbook.connect.codex_cli", return_value=None), \
                patch("inkbook.connect.Path.home", return_value=self.base), \
                patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()):
            connect_client(self.vault, "chatgpt-work")
            saved = settings.read_bytes()
            self.assertTrue(saved.startswith(original))
            self.assertEqual(tomllib.loads(saved.decode())["mcp_servers"]["inkbook"], stdio_server(self.vault))
            connect_client(self.vault, "codex")
            self.assertEqual(saved, settings.read_bytes())
            with self.assertRaisesRegex(ValueError, "不同的 inkbook"):
                connect_client(Vault(self.base / "another"), "codex")
            self.assertEqual(saved, settings.read_bytes())

    def test_fresh_mcp_clients_share_one_note_without_a_provider_key(self):
        dsh = yaml.safe_load(self.config("deepseek-harness"))[0]["insert"][0]["config"]
        other = json.loads(self.config("generic"))["mcpServers"]["inkbook"]

        async def invoke(config, operation, args):
            params = StdioServerParameters(command=config["command"], args=config["args"], cwd=self.base,
                                          env={"INKBOOK_PREVIEW":"file", "INKBOOK_TEXTBOOK_OFFLINE":"1"})
            async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
                init = await session.initialize()
                self.assertIn("记一下", init.instructions)
                self.assertIn(operation, [item.name for item in (await session.list_tools()).tools])
                receipt = await session.call_tool(operation, args)
                self.assertFalse(receipt.isError, receipt.content)
                return receipt.structuredContent

        async def record_then_reopen():
            created = await invoke(dsh, "create_note", {"course":"模电","chapter":"频响","title":"低通",
                                   "blocks":[{"key":"gain","text":"输出取在电容两端。"}]})
            matches = await invoke(other, "search_notes", {"notebook":"模电","query":"输出取在电容两端"})
            self.assertEqual(matches["results"][0]["id"], created["note_id"])
            reread = await invoke(other, "read_note", {"note_id":created["note_id"]})
            self.assertEqual(reread["blocks"][0]["id"], created["added"][0])
            self.assertEqual(reread["blocks"][0]["text"], "输出取在电容两端。")
            change = {"note_id":created["note_id"], "version":reread["version"], "after":created["added"][0],
                      "blocks":[{"key":"high-frequency","text":"高频时容抗变小。"}]}
            updated = await invoke(other, "insert_blocks", change)
            self.assertEqual(len(updated["added"]), 1)
            repeat = await invoke(dsh, "insert_blocks", {**change, "version":updated["version"]})
            self.assertEqual((repeat["version"], repeat["added"]), (updated["version"], []))

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY":"", "OPENAI_API_KEY":""}):
            asyncio.run(record_then_reopen())
