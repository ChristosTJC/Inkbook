import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from inkbook.circuits import rc_diagram
from inkbook.store import Conflict, Vault


class SubjectNotebookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.v = Vault(self.tmp.name)

    def legacy(self, note_id, course, chapter, title, conventions=()):
        note = dict(id=note_id, format=1, course=course, chapter=chapter, title=title,
                    paper="grid", updated="2020-01-01T00:00:00Z", blocks=[],
                    conventions=list(conventions))
        path = self.v.path(note_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(note, indent=1, ensure_ascii=False), encoding="utf-8")
        return path

    def test_old_sources_group_without_rewriting_and_share_conventions(self):
        a = self.legacy("old-a", "大学物理Ａ", "电磁场", "互感", ["12 表示 1 对 2"])
        b = self.legacy("old-b", "大学物理A", "力学", "两体问题")
        initial = [a.read_bytes(), b.read_bytes()]
        book, = self.v.notebooks()
        self.assertEqual(book["count"], 2)
        self.assertEqual(book["chapters"], [{"name": "力学", "count": 1}, {"name": "电磁场", "count": 1}])
        for ref in (book["id"], "大学物理a", "大学物理Ａ"):
            self.assertEqual({n["id"] for n in self.v.catalog(ref)}, {"old-a", "old-b"})
        self.assertEqual(self.v.context("old-b")["course_conventions"], ["12 表示 1 对 2"])
        registered = self.v.create_notebook("大学物理A", ["物A"])
        self.assertEqual((registered["id"], registered["status"]), (book["id"], "already_exists"))
        self.assertIn("物A", self.v.notebook("物Ａ")["aliases"])
        self.assertEqual(initial, [a.read_bytes(), b.read_bytes()])

    def test_empty_shelf_registration_is_idempotent_and_persistent(self):
        self.assertEqual(self.v.notebooks(), [])
        first = self.v.create_notebook("复变函数", ["复分析", "ＣＡ", "ca"])
        self.assertEqual((first["status"], first["count"], first["chapters"]), ("created", 0, []))
        self.assertEqual(first["url"], f"http://127.0.0.1:8765/?book={first['id']}")
        self.assertFalse(self.v.notes.exists())
        reopened = Vault(self.tmp.name)
        for ref in ("复变函数", "复变", "复分析", "CA", first["id"]):
            self.assertEqual(reopened.notebook(ref)["id"], first["id"])
            self.assertEqual(reopened.catalog(ref), [])
            self.assertEqual(reopened.search("留数", notebook=ref), [])
        seen = self.v.shelf_file.read_bytes()
        self.assertEqual(reopened.create_notebook("复分析", ["CA"])["status"], "already_exists")
        self.assertEqual(seen, self.v.shelf_file.read_bytes())

    def test_conflicting_conventions_keep_each_textbook_source(self):
        local = "下标 12 读作 1 对 2，第一下标为源线圈。"
        other = "下标 12 读作 2 对 1，第一下标为受感线圈。"
        shared = "正方向以本章电路图为准。"
        self.legacy("a-textbook", "大学物理", "教材乙·自感与互感", "互感电动势", [other, shared])
        self.legacy("z-current", "大学物理", "教材甲·电磁感应", "磁通与线圈", [local, shared])
        self.legacy("lab", "模拟电路", "耦合电感", "互感实验", ["实验组单独标记"])
        self.legacy("no-rule", "大学物理", "绪论", "物理量")
        context = self.v.context("z-current")
        self.assertEqual(context["conventions"], [local, shared])
        self.assertCountEqual(context["course_conventions"], [local, other, shared])
        self.assertEqual(context["course_convention_sources"], [
            {"note_id": "z-current", "chapter": "教材甲·电磁感应", "title": "磁通与线圈",
             "url": "http://127.0.0.1:8765/?note=z-current", "is_current": True, "conventions": [local, shared]},
            {"note_id": "a-textbook", "chapter": "教材乙·自感与互感", "title": "互感电动势",
             "url": "http://127.0.0.1:8765/?note=a-textbook", "is_current": False, "conventions": [other, shared]},
        ])

    def test_strict_scope_and_free_text_aliases(self):
        self.v.create_notebook("模拟电路", ["Analog 101"])
        low = self.v.create("模电", "滤波器", "电阻分压", [{"text": "元件两端的功率。"}])
        phys = self.v.create("大学物理", "力学", "功率", [{"text": "功率和平均功率"}])
        self.assertEqual(self.v.context(low["note_id"])["course"], "模拟电路")
        for ref in ("模电", "Analog 101", low["notebook_id"]):
            self.assertEqual([n["id"] for n in self.v.search("功率", notebook=ref)], [low["note_id"]])
        for query in ("模电的功率", "模拟电路中的功率", "analog 101 的功率"):
            self.assertEqual([n["id"] for n in self.v.search(query)], [low["note_id"]])
        both = self.v.search("模电和大物中的功率")
        self.assertEqual({n["id"] for n in both}, {low["note_id"], phys["note_id"]})
        self.assertEqual(len(self.v.notebooks()), 2)
        self.assertEqual(self.v.create("模电", "滤波器", "电阻分压", notebook=low["notebook_id"])["status"],
                         "already_exists")
        with self.assertRaises(ValueError):
            self.v.create("大学物理", "滤波器", "电阻分压", notebook="模电")
        for invalid in ("没有这门课", ""):
            with self.assertRaises(ValueError):
                self.v.catalog(invalid)
            with self.assertRaises(ValueError):
                self.v.search("功率", notebook=invalid)
            with self.assertRaises(ValueError):
                self.v.create("模电", "滤波器", "错本", notebook=invalid)

    def test_ambiguous_alias_does_not_merge_real_courses(self):
        a = self.v.create("概率论", "条件概率", "同名")
        b = self.v.create("概率论与数理统计", "条件概率", "同名")
        self.assertNotEqual(a["notebook_id"], b["notebook_id"])
        for action in (lambda: self.v.notebook("概率"), lambda: self.v.catalog("概率"),
                       lambda: self.v.search("同名", notebook="概率"),
                       lambda: self.v.create("概率", "条件概率", "条件")):
            with self.assertRaisesRegex(ValueError, "多本"):
                action()
        self.assertEqual([n["id"] for n in self.v.search("概率论与数理统计的同名")], [b["note_id"]])
        self.v.create_notebook("概率论", ["统计A"])
        before = self.v.shelf_file.read_bytes()
        for claimed in ("统计Ａ", "概率论", a["notebook_id"]):
            with self.assertRaisesRegex(ValueError, "已指向"):
                self.v.create_notebook("概率论与数理统计", [claimed])
        self.assertEqual(before, self.v.shelf_file.read_bytes())

    def test_probability_term_keeps_physics_results_in_global_search(self):
        physics = self.v.create("大学物理", "量子力学", "粒子位置的概率密度",
                                [{"text": "粒子位置的概率密度取决于波函数。"}])
        math = self.v.create("概率论", "条件概率", "贝叶斯定理")
        self.assertEqual(self.v.search("粒子位置的概率密度")[0]["id"], physics["note_id"])
        self.assertEqual([n["id"] for n in self.v.search("概率课里讲的概率密度")], [math["note_id"]])

    def test_upper_and_lower_semesters_require_an_unambiguous_destination(self):
        upper = self.v.create("大学物理（上册）", "力学", "能量")
        lower = self.v.create("大学物理·下册", "热学", "能量")
        self.v.create("模拟电路", "电源", "能量")
        for value in ("大物上册", "大物（上）", "大物上"):
            self.assertEqual(self.v.notebook(value)["id"], upper["notebook_id"])
        for value in ("大物(下册)", "大物下", "大物下册"):
            self.assertEqual(self.v.notebook(value)["id"], lower["notebook_id"])
        with self.assertRaisesRegex(ValueError, "大学物理"):
            self.v.notebook("大物")
        with self.assertRaisesRegex(ValueError, "多本"):
            self.v.create("大物", "新章节", "能量")
        self.assertEqual({n["id"] for n in self.v.search("大物的能量")}, {upper["note_id"], lower["note_id"]})
        self.assertEqual([n["id"] for n in self.v.search("大物下册的能量")], [lower["note_id"]])
        # A locally named course with the exact same title always owns its own notes.
        self.legacy("custom-upper", "大物上", "工程项目", "能量")
        self.assertEqual([n["id"] for n in self.v.catalog("大物上")], ["custom-upper"])

    def test_cross_process_registration_preserves_both_writes(self):
        src = ("import sys; from inkbook.store import Vault; "
               "print(Vault(sys.argv[1]).create_notebook(sys.argv[2])['status'])")
        cwd = Path(__file__).resolve().parents[1]
        processes = [subprocess.Popen([sys.executable, "-X", "utf8", "-c", src, self.tmp.name, course],
                                      cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for course in ("工程力学", "工程力学", "模糊数学")]
        results = []
        for process in processes:
            out, err = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, err.decode("utf-8"))
            results.append(out.decode().strip())
        self.assertCountEqual(results, ["created", "created", "already_exists"])
        self.assertEqual({b["course"] for b in self.v.notebooks()}, {"工程力学", "模糊数学"})

    def test_move_preserves_original_content_and_stable_links(self):
        img = self.v.asset(rc_diagram())
        ink = [{"tool": "arrow", "points": [[.1, .1], [.4, .8]], "color": "#ab4444"}]
        source = self.v.create("大学物里", "电磁场", "电阻", [
            {"text": "手动输入的公式 $U=IR$。", "key": "law"},
            {"kind": "image", "asset": img, "width": 60, "strokes": ink}])
        text_id, image_id = source["added"]
        note_id = source["note_id"]
        labeled = self.v.arrow(note_id, source["version"], text_id, image_id, "参见图")
        before = self.v.read(note_id)
        target = self.v.create_notebook("大学物理")
        with self.assertRaises(Conflict):
            self.v.move_note(note_id, source["version"], target["id"])
        moved = self.v.move_note(note_id, labeled["version"], "大物", chapter="直流电路")
        self.assertEqual((moved["note_id"], moved["notebook_id"], moved["status"]),
                         (note_id, target["id"], "moved"))
        self.assertEqual(moved["path"], "大学物理 → 直流电路 → 电阻")
        after = self.v.read(note_id)
        for k in ("id", "blocks", "arrows", "paper"):
            self.assertEqual(after[k], before[k])
        self.assertEqual(self.v.notebooks()[0]["count"], 1)
        self.assertEqual(len(self.v.notebooks()), 1)
        self.assertEqual(self.v.move_note(note_id, moved["version"], target["id"])["status"], "already_present")
        self.assertEqual(after["version"], self.v.read(note_id)["version"])
        other = self.v.create("电路原理", "直流电路", "电阻")
        with self.assertRaisesRegex(ValueError, "同名"):
            self.v.move_note(note_id, moved["version"], other["notebook_id"])
        self.assertEqual(after, self.v.read(note_id))


if __name__ == "__main__":
    unittest.main()
