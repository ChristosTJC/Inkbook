"""Exercise the actual chat CLI, notebook store and figure renderer with a scripted API peer."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from urllib.error import HTTPError

from inkbook.deepseek import StudyChat, completion
from inkbook.store import ROOT, Vault
from notebook import main


def function(call_id, name, **arguments):
    return {"id": call_id, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}


class DeepSeekTests(unittest.TestCase):
    def test_chat_without_an_image_model_or_a_codex_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Vault(tmp)
            low = vault.create("模拟电路", "滤波器", "一阶 RC 低通", [
                {"key": "cutoff", "text": r"$$f_c=\frac{1}{2\pi RC}$$"}])
            high = vault.create("模拟电路", "滤波器", "一阶 RC 高通", [{"text": "输出取在电阻上。"}])
            original_low, original_high = vault.read(low["note_id"]), vault.path(high["note_id"]).read_bytes()
            screenshot = ROOT / "examples/scope-waveform.png"
            sent = []
            statuses = []

            def peer(request, timeout):
                self.assertEqual(request.full_url, "https://api.deepseek.com/chat/completions")
                self.assertEqual(request.headers["Authorization"], "Bearer example-key")
                body = json.loads(request.data)
                self.assertEqual(body["model"], "deepseek-flash")
                self.assertNotIn("import_image", [t["function"]["name"] for t in body["tools"]])
                history = body["messages"]
                sent.append(history)
                user_index = max(i for i, m in enumerate(history) if m["role"] == "user")
                question = history[user_index]["content"]
                results = {}
                issued = {}
                for message in history[user_index + 1:]:
                    if message["role"] == "assistant":
                        self.assertEqual(message["reasoning_content"], "opaque-response-state")
                        for call in message.get("tool_calls", []):
                            issued[call["id"]] = call["function"]["name"]
                    if message["role"] == "tool":
                        name = issued[message["tool_call_id"]]
                        results[name] = json.loads(message["content"])
                        self.assertNotIn("error", results[name], results[name])
                calls = []
                answer = None
                image_turn = "示波器" in question
                if "为什么" in question:
                    answer = "频率越高，电容的容抗越小，分到的输出电压也越小。"
                elif not results:
                    if "刚才" in question:
                        self.assertTrue(any("容抗越小" in (msg.get("content") or "") for msg in history))
                    if "记一下，" in question:
                        self.assertEqual(vault.read(low["note_id"])["version"], original_low["version"])
                    if image_turn:
                        self.assertEqual(user_index, 1)  # /new starts a fresh conversation.
                        self.assertIn(screenshot.name, question)
                    calls = [function("lookup", "search_notes", query="一阶 RC 低通", notebook="模电")]
                elif "read_note" not in results:
                    selected = results["search_notes"]["results"][0]["id"]
                    self.assertEqual(selected, low["note_id"])
                    calls = [function("read", "read_note", note_id=selected)]
                    if image_turn:
                        calls.append(function("attach", "import_attachment", attachment_id="image-1"))
                    else:
                        calls.append(function("draw", "draw_diagram", template="rc-lowpass"))
                elif "insert_blocks" not in results:
                    note = results["read_note"]
                    if image_turn:
                        after = next(b["id"] for b in note["blocks"] if b.get("key") == "reason")
                        blocks = [{"kind":"image","key":"wave","asset":results["import_attachment"]["asset"]}]
                    else:
                        after = note["blocks"][0]["id"]
                        blocks = [{"key":"reason","text":"频率越高，电容容抗越小，分压随之减小。"},
                                  {"kind":"image","key":"circuit","asset":results["draw_diagram"]["asset"]}]
                    calls = [function("save", "insert_blocks", note_id=note["id"],
                                      version=note["version"], after=after, blocks=blocks)]
                else:
                    statuses.append(results["insert_blocks"]["status"])
                    answer = "已核对《模拟电路 → 滤波器 → 一阶 RC 低通》。"
                message = {"role":"assistant","content":answer,"reasoning_content":"opaque-response-state"}
                if calls:
                    for call in calls:
                        call["id"] += "-" + str(len(sent))
                    message["tool_calls"] = calls
                choice = {"finish_reason": "tool_calls" if calls else "stop", "message": message}
                return io.BytesIO(json.dumps({"choices":[choice]}).encode())

            lines = ["为什么高频输出变小？", "把刚才那个原因记一下，顺手画个图",
                     "这段也记一下", "/new", f'/attach "{screenshot}"', "把示波器截图贴到低通解释下面", "/quit"]
            terminal = io.StringIO()
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY":"example-key", "INKBOOK_PREVIEW":"file", "INKBOOK_TEXTBOOK_OFFLINE":"1"}), \
                    patch.object(sys, "argv", ["notebook.py","--vault",tmp,"chat","--model","deepseek-flash"]), \
                    patch.object(sys, "stdin", io.StringIO("\n".join(lines) + "\n")), \
                    patch("inkbook.deepseek.urlopen", side_effect=peer), redirect_stdout(terminal):
                main()
            self.assertEqual(statuses, ["saved", "already_present", "saved"])
            text = terminal.getvalue()
            self.assertIn("file:///", text)
            self.assertNotIn("example-key", text)
            self.assertNotIn("opaque-response-state", text)
            notes = vault.read(low["note_id"])["blocks"]
            self.assertEqual([b["key"] for b in notes], ["cutoff", "reason", "wave", "circuit"])
            self.assertEqual(notes[0], original_low["blocks"][0])
            self.assertEqual(vault.path(high["note_id"]).read_bytes(), original_high)
            self.assertEqual(vault.asset_path(notes[2]["asset"]).read_bytes(), screenshot.read_bytes())
            drawing = vault.asset_path(notes[3]["asset"]).read_text(encoding="utf-8")
            for label in ("输入", "输出", "GND"):
                self.assertIn(label, drawing)
            transmitted = json.dumps(sent, ensure_ascii=False)
            for local_only in ("data:image/", "iVBORw0KGgo", screenshot.parent.name + "/", "preview_file", "file:///"):
                self.assertNotIn(local_only, transmitted)

    def test_only_student_selected_attachments_are_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = StudyChat(Vault(tmp), None)
            unknown = session.call_tool({"name":"import_attachment", "arguments":'{"attachment_id":"not-selected"}'})
            self.assertIn("error", unknown)
            self.assertIn("error", session.call_tool({"name":"import_image", "arguments":'{"path":"other.png"}'}))
            self.assertIn("error", session.call_tool({"name":"insert_blocks", "arguments":"{"}))

    def test_api_errors_are_actionable(self):
        denied = HTTPError("https://api.deepseek.com/chat/completions", 401, "Denied", {},
                           io.BytesIO(b'{"error":{"message":"Invalid test-secret"}}'))
        with patch("inkbook.deepseek.urlopen", side_effect=denied):
            with self.assertRaisesRegex(ValueError, "401") as problem:
                completion("test-secret", "deepseek-flash", [], [])
            self.assertNotIn("test-secret", str(problem.exception))
