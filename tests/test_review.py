"""Course-scoped recall cards use the original student notes for their answers."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from examples.stdio_client import client
from inkbook.api import dispatch
from inkbook.store import Conflict, ROOT, Vault


class CourseReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v = Vault(tmp.name)
        self.v.create_notebook("模拟电路")
        self.rc = self.v.create("模拟电路","滤波器","一阶 RC 低通",[
            {"key":"mistake","label":"为什么高频会衰减","text":"RC_ANSWER：电容的容抗变小，分得的输出电压也变小。"},
            {"key":"quote","kind":"aside","text":"“我当时以为电流大，电容电压就一定大。”",
             "review_question":"我当时混淆了哪两个量？"},
            {"key":"generic","label":"为什么","text":"这是一条背景说明。"},
            {"key":"statement","label":"截止频率","text":"记录实验条件。"}])
        self.prob = self.v.create("概率论","分布","密度",[
            {"key":"boundary","text":"**问：** 积分域为什么要分段？\n**答：** PROB_ANSWER 直线越过了单位正方形的顶点。"}])

    def call(self, name, course="模拟电路", **args):
        return dispatch(self.v, name, {"notebook":course, **args})

    @staticmethod
    def ids(card):
        return {k:card[k] for k in ("note_id","block_id")}

    def test_old_questions_without_migration_or_answer_leak(self):
        before = self.v.path(self.rc["note_id"]).read_bytes()
        deck = self.call("review_deck","模电")
        self.assertEqual([c["question"] for c in deck["cards"]],["为什么高频会衰减","我当时混淆了哪两个量？"])
        self.assertEqual(deck["course"],"模拟电路")
        self.assertNotIn("RC_ANSWER",json.dumps(deck, ensure_ascii=False))
        self.assertTrue(all(c["state"]=="new" for c in deck["cards"]))
        prob = self.call("review_deck","概率")["cards"][0]
        self.assertEqual(prob["question"],"积分域为什么要分段？")
        self.assertNotIn("PROB_ANSWER",str(prob))
        shown = self.call("review_answer","概率",**self.ids(prob))
        self.assertEqual(shown["revision"],prob["revision"])
        self.assertEqual(shown["answer_text"],"PROB_ANSWER 直线越过了单位正方形的顶点。")
        self.assertIn("**问：**",shown["block"]["text"])
        self.assertEqual(shown["url"],prob["url"])
        self.assertEqual(before,self.v.path(self.rc["note_id"]).read_bytes())
        self.assertFalse((self.v.root/"review-progress.json").exists())

    def test_update_invalidates_only_current_answer_and_preserves_source(self):
        old = self.call("review_deck")["cards"][0]
        location = self.ids(old)
        before = self.v.path(old["note_id"]).read_bytes()
        self.call("review_mark",**location,revision=old["revision"],state="known")
        self.call("review_mark",**location,revision=old["revision"],state="known")
        self.assertEqual(before,self.v.path(old["note_id"]).read_bytes())
        self.v = Vault(self.v.root)
        self.assertEqual(self.call("review_deck")["cards"][-1]["state"],"known")
        self.v.settings(old["note_id"],self.v.read(old["note_id"])["version"],paper="grid")
        self.assertEqual(self.call("review_deck")["cards"][-1]["state"],"known")
        self.v.edit(old["note_id"],self.v.read(old["note_id"])["version"],old["block_id"],{"text":"修改后的实际解释。"})
        changed = self.call("review_deck")["cards"][0]
        self.assertEqual(changed["state"],"new")
        self.assertNotEqual(changed["revision"],old["revision"])
        with self.assertRaises(Conflict):
            self.call("review_mark",**location,revision=old["revision"],state="again")
        self.assertEqual(self.call("review_answer",**location)["answer_text"],"修改后的实际解释。")
        with self.assertRaisesRegex(ValueError,"课程"):
            self.call("review_answer","概率",**location)

    def test_concurrent_marks_and_question_edit(self):
        cards = self.call("review_deck")["cards"]
        def save(card):
            return self.call("review_mark",**self.ids(card),revision=card["revision"],state="again")
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(save,cards))
        self.assertTrue(all(c["state"]=="again" for c in self.call("review_deck")["cards"]))
        quote = cards[1]
        original = self.call("review_answer",**self.ids(quote))["block"]["text"]
        r = self.v.edit(quote["note_id"],self.v.read(quote["note_id"])["version"],quote["block_id"],
                        {"review_question":"为什么电流变大，容抗上的电压仍可能减小？"})
        updated = self.call("review_answer",**self.ids(quote))
        self.assertEqual(updated["block"]["text"], original)
        self.assertNotEqual(updated["revision"],quote["revision"])
        self.v.edit(quote["note_id"],r["version"],quote["block_id"],{"review_question":""})
        self.assertEqual(len(self.call("review_deck")["cards"]),1)
        self.v.move_note(quote["note_id"],self.v.read(quote["note_id"])["version"],"概率","电路例题")
        self.assertEqual(self.call("review_deck")["cards"],[])
        self.assertIn(cards[0]["block_id"],[c["block_id"] for c in self.call("review_deck","概率")["cards"]])
        with self.assertRaisesRegex(ValueError,"课程"):
            save(cards[0])

    def test_inline_question_images_and_non_questions(self):
        img = self.v.asset((ROOT/"examples/scope-waveform.png").read_bytes())
        note = self.v.create("大学物理","实验","读图",[
            {"kind":"image","asset":img,"label":"哪条曲线是输入信号？","caption":"CH1 为输入。"},
            {"text":"问：应观察哪一段波形？答：**稳态段**。"},
            {"label":"高频会衰减，因为分压发生变化","text":"陈述句不应出现在题目列表。"},
            {"label":"研究什么是交流增益","text":"陈述性标题。"},
            {"text":"为什么？\n单有一个通用反问。"},
            {"text":"电流为什么会变？"},  # No answer to reveal.
        ])
        cards = self.call("review_deck","大学物理")["cards"]
        self.assertEqual(len(cards),2)
        self.assertEqual(self.call("review_answer","大学物理",**self.ids(cards[1]))["answer_text"],"**稳态段**。")
        shown = self.call("review_answer","大学物理",**self.ids(cards[0]))
        self.assertEqual(shown["block"]["asset"],img)
        self.assertEqual(shown["answer_text"],"CH1 为输入。")
        self.call("review_mark","大学物理",**self.ids(cards[0]),revision=cards[0]["revision"],state="known")
        resized = self.v.edit(note["note_id"],note["version"],cards[0]["block_id"],{"width":64,"align":"right"})
        self.assertEqual(self.call("review_deck","大学物理")["cards"][-1]["state"],"known")
        self.v.edit(note["note_id"],resized["version"],cards[0]["block_id"],
                    {"strokes":[{"tool":"arrow","color":"#cf5333","points":[[0.2,0.1],[0.5,0.4]]}]})
        self.assertEqual(self.call("review_deck","大学物理")["cards"][0]["state"],"new")

    def test_old_answer_in_title_is_revealed_only_on_request(self):
        self.v.create("电路分析","频率响应","RC 串联分压",[
            {"label":"为什么高频会衰减：电容容抗随频率升高而变小","text":"这是一行随手记的细节。"},
            {"label":"为什么高频会衰减——电容分压变小","text":"输出取在电容两端。"},
            {"text":"在输出空载时：为什么截止频率仍取决于 RC？答：时间常数由电阻和电容的乘积决定。"},
            {"text":"为什么输出会滞后：相角由复阻抗决定。"},
            {"text":"**问：** 截止频率公式的适用条件\n**答：** 输入为理想电压源，输出空载。"}])
        cards = self.call("review_deck","电路分析")["cards"]
        self.assertEqual([c['question'] for c in cards],['为什么高频会衰减','为什么高频会衰减',
                         '在输出空载时：为什么截止频率仍取决于 RC？','为什么输出会滞后','截止频率公式的适用条件'])
        answers = [self.call("review_answer","电路分析",**self.ids(c))["answer_text"] for c in cards]
        self.assertEqual(self.call("review_answer","电路分析",**self.ids(cards[0]))["answer_label"],"")
        for word,answer in zip(['容抗随','分压变小','时间常数','相角','理想电压源'],answers):
            self.assertNotIn(word,str(cards))
            self.assertIn(word,answer)

    def test_hide_and_restore_legacy_and_explicit_questions(self):
        cards = self.call("review_deck")["cards"]
        source = self.v.read(self.rc['note_id'])
        for c in cards:
            self.call("review_mark",**self.ids(c),revision=c["revision"],state="known")
            self.v.edit(c["note_id"],self.v.read(c["note_id"])["version"],c["block_id"],{"review_excluded":True})
        self.assertEqual(self.call("review_deck")["cards"],[])
        with self.assertRaisesRegex(ValueError,"未加入"):
            self.call("review_answer",**self.ids(cards[0]))
        for c in cards:
            self.v.edit(c["note_id"],self.v.read(c["note_id"])["version"],c["block_id"],{"review_excluded":False})
        restored = self.call("review_deck")["cards"]
        self.assertEqual([c["question"] for c in restored],[c["question"] for c in cards])
        self.assertTrue(all(c["state"]=="known" for c in restored))
        self.assertEqual(self.v.read(self.rc['note_id'])['blocks'],source['blocks'])

    def test_mcp_and_cli_share_real_progress(self):
        from inkbook.deepseek import StudyChat
        quote = "“密度曲面的高度要乘底面面积，才得到对应的小块概率。”"
        with client(self.v) as call:
            card = call("review_deck",notebook="模电")["cards"][0]
            shown = call("review_answer",notebook="模电",**self.ids(card))
            call("review_mark",notebook="模电",**self.ids(card),revision=shown["revision"],state="again")
            new = call("create_note",course="概率论",chapter="联合分布",title="为什么要积分",blocks=[
                {"key":"quote","text":quote,"review_question":"从密度曲面的一点到概率，还差什么？"},
                {"key":"background","label":"什么叫积分区域？","text":"本题在单位正方形内。","review_excluded":True}])
        out = subprocess.run([sys.executable,"-X","utf8",str(ROOT/"notebook.py"),"--vault",str(self.v.root),
                              "call","review_deck","--json",json.dumps({"notebook":"模电"},ensure_ascii=False)],
                             capture_output=True,encoding="utf-8",check=True)
        self.assertEqual(json.loads(out.stdout)["cards"][0]["state"],"again")
        self.assertNotIn("RC_ANSWER",out.stdout)
        chat = StudyChat(self.v, lambda *args:None, show_link=lambda href:None)
        def ask(tool, **args):
            with patch.dict(os.environ, {"INKBOOK_PREVIEW":"file"}):
                return chat.call_tool({"name":tool, "arguments":json.dumps({"notebook":"概率",**args})})
        authored = [c for c in ask("review_deck")["cards"] if c["note_id"] == new["note_id"]]
        self.assertEqual([c["question"] for c in authored],["从密度曲面的一点到概率，还差什么？"])
        self.assertEqual(ask("review_answer",**self.ids(authored[0]))["block"]["text"],quote)

    def test_reader_reveals_then_detects_an_edited_answer(self):
        from browser_bridge import exchange
        server = SimpleNamespace(v=self.v, server_port=self.v.port)
        def post(name, **args):
            raw = json.dumps({"notebook":"模电", **args}).encode()
            message = {"method":"POST", "path":"/api/"+name,
                       "headers":{"content-type":"application/json","x-inkbook":"1"},
                       "body":base64.b64encode(raw).decode()}
            reply = exchange(server, message)
            return reply["status"], json.loads(base64.b64decode(reply["body"]))
        status, page = post("review_deck")
        self.assertEqual(status,200)
        card = page["cards"][0]
        status, revealed = post("review_answer", **self.ids(card))
        self.assertEqual(status,200)
        self.assertIn("RC_ANSWER",revealed["answer_text"])
        self.v.edit(card["note_id"],self.rc["version"],card["block_id"],{"text":"新的原稿。"})
        status, _ = post("review_mark", **self.ids(card), revision=revealed["revision"], state="known")
        self.assertEqual(status,409)
        self.assertEqual(post("review_deck")[1]["cards"][0]["state"],"new")


if __name__ == "__main__":
    unittest.main()
