import hashlib
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from inkbook.circuits import rc_diagram
from inkbook.store import Conflict,Vault


class NotebookTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.v=Vault(self.tmp.name)
        self.n=self.v.create("大学物理","电磁感应","互感",[
            {"key":"definition","text":r"$\Psi_{12}=M_{12}I_1$"}],
            conventions=["12 表示 1 对 2，第一下标为源线圈。"])
        self.id=self.n["note_id"]
        self.anchor=self.n["added"][0]

    def test_exact_retry_and_concurrent_conflict(self):
        version=self.v.read(self.id)["version"]
        gate=Barrier(2)
        def write(i):
            gate.wait()
            try:
                self.v.insert(self.id,version,self.anchor,[{"key":"extra-"+str(i),"text":"条件 "+str(i)}])
                return "ok"
            except Conflict:
                return "conflict"
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(write,[1,2]),["ok","conflict"])
        saved=self.v.read(self.id)
        extra=saved["blocks"][1]
        twice=self.v.insert(self.id,version,self.anchor,[{"key":extra["key"],"text":"换了措辞，含义相同。"}])
        self.assertEqual(twice["status"],"already_present")
        self.assertEqual(twice["version"],saved["version"])

    def test_disk_revision_and_course_convention(self):
        old=self.v.read(self.id)
        data=json.loads(self.v.path(self.id).read_bytes())
        data["blocks"][0]["text"]+="（手工补记）"
        self.v.path(self.id).write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        with self.assertRaises(Conflict):
            self.v.edit(self.id,old["version"],self.anchor,{"text":"过时版本"})
        sibling=self.v.create("大学物理","电磁感应","互感电动势")
        context=self.v.context(sibling["note_id"])
        self.assertIn("第一下标为源线圈",context["course_conventions"][0])
        self.assertIn("手工补记",self.v.read(self.id)["blocks"][0]["text"])

    def test_partial_repeat_places_new_content_below_existing_explanation(self):
        explanation = {"key":"why", "text":"上一段解释"}
        one = self.v.insert(self.id,self.n["version"],self.anchor,[explanation])
        two = self.v.insert(self.id,one["version"],self.anchor,[explanation,{"key":"graph","text":"配图说明"}])
        self.assertEqual(two["existing"],one["added"])
        self.assertEqual([b["key"] for b in self.v.read(self.id)["blocks"]],["definition","why","graph"])

    def test_search_and_ids(self):
        low=self.v.create("模拟电路","滤波器","一阶 RC 低通",[{"key":"law","text":"记录截止频率与分压关系。"}])
        self.v.create("模拟电路","滤波器","一阶 RC 高通")
        self.assertEqual(self.v.search("为什么输出取在电容两端时高频信号会衰减")[0]["id"],low["note_id"])
        self.assertEqual(self.v.search("半功率点")[0]["id"],low["note_id"])
        self.assertEqual(self.v.create("模拟电路","滤波器","一阶 RC 低通")["status"],"already_exists")
        with self.assertRaises(ValueError):self.v.path("../other")
        with self.assertRaises(ValueError):self.v.asset_path("../private")

    def test_image_source_and_annotation(self):
        raw=rc_diagram();key=self.v.asset(raw)
        self.assertIn("输出","".join(self.v.asset_path(key).read_text(encoding="utf-8")))
        b=self.v.insert(self.id,self.n["version"],self.anchor,[{"kind":"image","asset":key,"caption":"电路"}])
        stroke={"tool":"arrow","points":[[.2,.3],[.6,.8]],"weight":.004,"color":"#ae6040"}
        edited=self.v.edit(self.id,b["version"],b["added"][0],{"strokes":[stroke],"width":66})
        edited=self.v.edit(self.id,edited["version"],b["added"][0],{"caption":"输入和输出共地"})
        self.v.arrange(self.id,edited["version"],b["added"][0],after=None)
        block=Vault(self.tmp.name).read(self.id)["blocks"][0]
        self.assertEqual((block["strokes"],block["width"],block["asset"]),([stroke],66,key))
        self.assertEqual(hashlib.sha256(self.v.asset_path(key).read_bytes()).hexdigest(),key.split(".")[0])
        with self.assertRaises(ValueError):
            self.v.asset(b'<svg viewBox="0 0 1 1"><script>alert(1)</script></svg>')

    def test_margin_arrows_follow_block_ids_and_preserve_other_ink(self):
        second=self.v.insert(self.id,self.n["version"],self.anchor,[{"text":"看这里"},{"text":"另一个条件"}])
        b,c=second["added"]
        self.assertEqual(self.v.context(self.id)["arrows"],[])
        link=self.v.arrow(self.id,second["version"],self.anchor,b,"补充","left")
        again=self.v.arrow(self.id,second["version"],self.anchor,b,"补充","left")
        self.assertEqual((again["status"],again["version"]),("already_present",link["version"]))
        with self.assertRaises(Conflict):
            self.v.arrow(self.id,second["version"],self.anchor,c,"旧版本")
        other=self.v.arrow(self.id,link["version"],self.anchor,c,"条件")
        moved=self.v.arrange(self.id,other["version"],b,after=c)
        self.assertEqual(self.v.read(self.id)["arrows"][0]["target"],b)
        changed=self.v.arrow(self.id,moved["version"],b,self.anchor,"索引","right",link["arrow_id"])
        neat=self.v.settings(self.id,changed["version"],handwriting="neat")
        self.v.arrange(self.id,neat["version"],b,remove=True)
        doc=self.v.context(self.id)
        self.assertEqual([a["id"] for a in doc["arrows"]],[other["arrow_id"]])
        self.assertEqual(doc["handwriting"],"neat")
        with self.assertRaises(ValueError):
            self.v.arrow(self.id,doc["version"],self.anchor,b)


if __name__=="__main__":
    unittest.main()
