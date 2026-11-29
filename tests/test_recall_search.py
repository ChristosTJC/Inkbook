"""Find the passage a student remembers, inside both a running reader and a file snapshot."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import url2pathname

from examples.stdio_client import client
from inkbook.deepseek import StudyChat
from inkbook.store import ROOT, Vault
from inkbook.viewer import with_viewer


class RecallSearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.v = Vault(tmp.name,8877)
        self.low = self.v.create("模拟电路","滤波器","一阶 RC 低通",[
            {"text":"截止频率满足 $f_c=1/(2πRC)$。"},
            {"label":"当时卡住的地方","text":"我的疑问：高频电流明明更容易通过电容，为什么输出变小？"},
            {"key":"private-fix-tag","label":"想通的那一步",
             "text":"分清电流和电压。电容的容抗减小，电阻分得主要电压，电容两端测得的电压随之下降。\n\n"
                    "[教材依据 · 《模电讲义》书页 2](http://127.0.0.1:8877/textbooks/tb-evidence/book.pdf#page=2)"}])
        self.high = self.v.create("模拟电路","滤波器","一阶 RC 高通",[
            {"text":"输出端跨接电阻。电容两端的电压和电阻两端的电压随频率变化不同。"}])

    def test_exam_week_wording_finds_the_doubt_or_its_explanation(self):
        for query,index in [("频率越高越容易过去，怎么读数反而低了",1),("之前我把电流和电压搞混的地方",2)]:
            with self.subTest(query=query):
                first = self.v.search(query,notebook="模电")[0]
                self.assertEqual(first["id"],self.low["note_id"])
                match = first["matches"][0]
                self.assertEqual(match["block"],self.low["added"][index])
                self.assertEqual(urlsplit(match["url"]).fragment,match["block"])
                self.assertEqual(first["url"],match["url"])

    def test_excerpt_covers_late_match_and_keys_and_addresses_stay_hidden(self):
        phrase = "断开射极旁路电容后电压增益会变小"
        topic = self.v.create("模拟电路","频率响应","交流等效电路",[
            {"text":"先从偏置点出发求小信号变化量。"*28+phrase+"，因为射极电阻引入负反馈。"}])
        best = self.v.search(phrase,notebook="模电")[0]
        self.assertEqual(best["id"],topic["note_id"])
        excerpt = best["matches"][0]["excerpt"]
        self.assertIn(phrase,excerpt)
        self.assertTrue(excerpt.startswith("…"))
        self.assertLessEqual(len(excerpt),210)
        stored = self.v.search("private-fix-tag",notebook="模电")[0]["matches"][0]
        self.assertEqual(stored["block"],self.low["added"][2])
        self.assertNotIn("private-fix-tag",stored["excerpt"])
        self.assertNotIn("127.0.0.1",stored["excerpt"])
        self.assertIn("书页 2",stored["excerpt"])

    def test_selected_course_label_does_not_turn_an_absent_topic_into_a_result(self):
        self.assertEqual(self.v.search("模电 哈达玛矩阵",notebook="模电"),[])
        self.assertEqual(len(self.v.search("模电",notebook="模电")),2)

    def test_search_includes_saved_question_and_keeps_course_term_in_concept(self):
        topic = self.v.create("概率论","联合分布","连续型随机变量",[
            {"review_question":"概率密度有高度，为什么一条线上的概率仍为零？","text":"概率等于曲面下方对应的体积。"}])
        match = self.v.search("概率课里讲的概率密度",notebook="概率")[0]["matches"][0]
        self.assertEqual(match["block"],topic["added"][0])
        self.assertIn("概率密度有高度",match["excerpt"])

    def test_file_fallback_resolves_all_result_and_match_links_once(self):
        rows = self.v.search("电容",notebook="模电")
        self.assertGreaterEqual(len(rows),2)
        with patch.dict(os.environ,{"INKBOOK_PREVIEW":"auto"}), patch("inkbook.viewer.ensure_viewer",side_effect=PermissionError("offline")) as start:
            actual = with_viewer(self.v,rows)
            start.assert_called_once_with(self.v)
        for row in actual:
            self.assertEqual(row["url"],row["matches"][0]["url"])
            for match in row["matches"]:
                uri = urlsplit(match["url"])
                self.assertEqual((uri.scheme,uri.fragment),("file",match["block"]))
                self.assertTrue(Path(url2pathname(uri.path)).is_file())
                self.assertTrue(match["editor_url"].startswith("http://127.0.0.1:8877/"))
        with patch("inkbook.viewer.ensure_viewer") as start:
            self.assertEqual(with_viewer(self.v,[]),[])
            start.assert_not_called()

    def test_real_mcp_cli_and_deepseek_return_the_hit(self):
        query = "之前我把电流和电压搞混的地方"
        data = json.dumps({"query":query,"course":"模电"},ensure_ascii=False)
        with client(self.v) as call:
            mcp = call("search_notes",course="模电",query=query)["results"][0]
        result = subprocess.run([sys.executable,"-X","utf8",str(ROOT/"notebook.py"),"--vault",str(self.v.root),
                                 "call","search","--viewer"],input=data,encoding="utf8",capture_output=True,timeout=30,
                                env={**os.environ,"INKBOOK_PREVIEW":"file"})
        self.assertEqual(result.returncode,0,result.stderr)
        cli = json.loads(result.stdout)[0]
        self.assertEqual(cli["url"],mcp["url"])
        self.assertTrue(cli["url"].endswith("#"+self.low["added"][2]))
        displayed = []
        chat = StudyChat(self.v,None,show_link=displayed.append)
        with patch.dict(os.environ,{"INKBOOK_PREVIEW":"file","INKBOOK_TEXTBOOK_OFFLINE":"1"}):
            answer = chat.call_tool({"name":"search_notes","arguments":data})
            self.assertIn(cli["url"],displayed[0])
            self.assertNotIn("file:",json.dumps(answer))
            displayed.clear()
            args = {"query":query,"course":"模电","for_recording":True}
            chat.call_tool({"name":"search_notes","arguments":json.dumps(args)})
            self.assertEqual(displayed,[])


if __name__=="__main__":
    unittest.main()
