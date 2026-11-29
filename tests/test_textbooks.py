"""Exercise first-note book acquisition, page evidence and persistence at the public entry points."""
import io
import base64
import json
import os
import tempfile
import unittest
import zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf

from examples.stdio_client import client
from inkbook import textbook_sources as sources, textbooks
from inkbook.api import dispatch
from inkbook.deepseek import StudyChat, search_web
from inkbook.store import Vault
from inkbook.textbook_index import calibrated_labels, observed_label


def make_pdf(path, edition="Second Edition", title="Filter Theory"):
    with pymupdf.open() as doc:
        for body in (title+"\n"+edition, "1 Filters\nTransfer functions",
                     "1.1 Cutoff\nCapacitive reactance falls as frequency rises."):
            doc.new_page().insert_text((55,85), body)
        doc.set_metadata({"title":title,"author":"Ada Example"})
        doc.set_toc([[1,"1 Filters",2],[2,"1.1 Cutoff",3]])
        doc.set_page_labels([{"startpage":0,"prefix":"","style":"r","firstpagenum":1},
                             {"startpage":1,"prefix":"","style":"D","firstpagenum":1}])
        doc.save(path)
    return path


class Response(io.BytesIO):
    def __init__(self, url, body, kind):
        super().__init__(body)
        self.url = url
        self.headers = Message()
        self.headers["Content-Type"] = kind
        self.headers["Content-Length"] = str(len(body))

    def geturl(self):
        return self.url


class TextbookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.v = Vault(self.root/"notes")
        self.pdf = make_pdf(self.root/"Filter Theory.pdf")

    def test_local_first_shared_folder_and_grade_isolation(self):
        book = self.v.create_notebook("模拟电路")
        external = self.root/"期末复习"/"模电"
        external.mkdir(parents=True)
        target = external/"滤波理论-第七版.pdf"
        self.pdf.rename(target)
        with patch.dict(os.environ, {"INKBOOK_COURSE_DIR":str(external.parent)}), patch.object(sources,"search_catalog") as online:
            result = textbooks.prepare(self.v,book["id"],grade="大二",title="滤波理论",edition="第7版")
            self.assertEqual(result["status"],"ready")
            self.assertEqual(textbooks.prepare(self.v,"模电")["book"]["book_id"], result["book"]["book_id"])
            online.assert_not_called()
        primary = result["book"]
        self.assertEqual(Path(primary["original_path"]).read_bytes(),target.read_bytes())
        self.assertIn("1.1 Cutoff",Path(primary["index_path"]).read_text(encoding="utf8"))
        newer = make_pdf(self.root/"new.pdf","Third Edition")
        second = textbooks.install(self.v,"模拟电路",newer,grade="大三",title="滤波理论",edition="第8版")["book"]
        self.assertNotEqual(second["book_id"],primary["book_id"])
        self.assertEqual(textbooks.lookup(self.v,"模电",grade="大三",book_id=primary["book_id"],page=3)["results"],[])
        with self.assertRaisesRegex(ValueError,"年级"):
            textbooks.lookup(self.v,"模电","Cutoff")
        self.assertEqual(len(textbooks.list_books(self.v,"模电")["books"]),2)

    def test_download_follows_official_full_file_and_rejects_other_editions(self):
        origin, full = "https://author.example/book", "https://author.example/book.pdf"
        seen = []
        def peer(url,timeout=15):
            seen.append(url)
            if url==origin:
                return Response(url,b'<a href="sample.pdf">Preview PDF</a><a href="/book.pdf">Complete PDF</a>',"text/html")
            self.assertEqual(url,full)
            return Response(url,self.pdf.read_bytes(),"application/pdf")
        with patch.object(sources,"open_public",side_effect=peer):
            actual = textbooks.download_book(self.v,"电子学","Filter Theory",origin,edition="2",grade="二年级")
            self.assertEqual(actual["book"]["source_url"],origin)
            self.assertEqual(seen,[origin,full])
            self.assertEqual(Path(actual["book"]["original_path"]).read_bytes(),self.pdf.read_bytes())
            with self.assertRaisesRegex(ValueError,"版次"):
                textbooks.download_book(self.v,"电子学","Filter Theory",origin,edition="3",grade="三年级")
            with self.assertRaisesRegex(ValueError,"书名"):
                textbooks.download_book(self.v,"电子学","Probability Models",origin,edition="2",grade="三年级")
            with self.assertRaisesRegex(ValueError,"完整"):
                textbooks.download_book(self.v,"电子学","Filter Theory",origin,"https://author.example/sample.pdf")
        self.assertEqual(len(textbooks.list_books(self.v,"电子学")["books"]),1)

    def test_first_note_auto_download_then_no_repeat_query(self):
        listing = dict(title="Filter Theory",edition="2",author="Ada Example",isbn=["100"],
                       source_url="https://author.example/",download_url="https://author.example/full.pdf",access="开放全文")
        with patch.dict(os.environ,{"INKBOOK_TEXTBOOK_OFFLINE":"0"}), patch.object(sources,"search_catalog",return_value=[listing]) as catalog, patch.object(sources,"open_public",side_effect=lambda url,timeout:Response(url,self.pdf.read_bytes(),"application/pdf")):
            acquired = textbooks.prepare(self.v,"自动控制",grade="大三",title="Filter Theory",edition="2")
            self.assertEqual(acquired["status"],"ready")
            self.assertEqual(acquired["book"]["pages"],3)
            self.assertEqual(textbooks.prepare(self.v,"自动控制",grade="大三")["book"]["book_id"],acquired["book"]["book_id"])
            self.assertEqual(catalog.call_count,1)

    def test_new_edition_in_same_grade_keeps_old_file_without_misattribution(self):
        from inkbook.textbook_tools import TextbookSession
        old = textbooks.install(self.v,'信号',self.pdf,grade='大二',title='Filter Theory',edition='2')['book']
        newer = make_pdf(self.root/'third.pdf','Third Edition')
        current = textbooks.install(self.v,'信号',newer,grade='大二',title='Filter Theory',edition='3')['book']
        session = TextbookSession(self.v)
        def block(b):
            return {'key':'cutoff','text':'Frequency response.','textbook_ref':{'book_id':b['book_id'],'page':3}}
        with self.assertRaisesRegex(ValueError,'版本'):
            session.cited_blocks('信号','大二',[block(old)])
        self.assertIn('教材依据',session.cited_blocks('信号','大二',[block(current)])[0]['text'])
        self.assertTrue(Path(old['original_path']).is_file())

    def test_ambiguous_or_unavailable_preserves_notes_and_retries(self):
        originals = [{"title":"Filter Theory","edition":e,"source_url":"https://author.example/"+e,
                      "download_url":"https://author.example/"+e+".pdf"} for e in ("1","2")]
        with patch.dict(os.environ,{"INKBOOK_TEXTBOOK_OFFLINE":"0"}), patch.object(sources,"search_catalog",return_value=originals) as search:
            result = textbooks.prepare(self.v,"信号",title="Filter Theory")
            self.assertEqual(result["status"],"choose_source")
            self.assertEqual(len(result["candidates"]),2)
            textbooks.prepare(self.v,"信号")
            self.assertEqual(search.call_count,1)
            textbooks.prepare(self.v,"信号",refresh=True)
            self.assertEqual(search.call_count,2)
        with patch.dict(os.environ,{"INKBOOK_TEXTBOOK_OFFLINE":"1"}):
            receipt = dispatch(self.v,"create",{"course":"概率论","chapter":"分布","title":"条件概率"},local=True)
            self.assertEqual(receipt["textbook_status"],"search_unavailable")
            self.assertEqual(self.v.read(receipt["note_id"])["title"],"条件概率")

    def test_distinct_mcp_processes_verified_page_near_formula(self):
        low = self.v.create("模拟电路","滤波器","一阶 RC 低通",[{"key":"formula","text":"$f_c=1/(2πRC)$"}])
        high = self.v.create("模拟电路","滤波器","一阶 RC 高通",[{"text":"输出跨电阻。"}])
        untouched = self.v.path(high["note_id"]).read_bytes()
        with client(self.v) as call:
            book = call("import_textbook",course="模拟电路",grade="大二",path=str(self.pdf),title="Filter Theory",edition="2")["book"]
        with client(self.v) as call:
            self.assertEqual(call("prepare_textbook",course="模电",grade="大二")["book"]["book_id"],book["book_id"])
            hit = call("search_notes",course="模电",query="Cutoff",grade="大二",for_recording=True)["textbook"]["results"][0]
            args = dict(note_id=low["note_id"],after=self.v.read(low["note_id"])["blocks"][0]["id"],version=low["version"],grade="大二")
            new = {"key":"reactance","text":"Capacitive reactance falls as frequency rises."}
            self.assertEqual(call("insert_blocks",**args,blocks=[new])["status"],"read_textbook_first")
            page = call("lookup_textbook",course="模拟电路",grade="大二",book_id=book["book_id"],page=hit["page"])["results"][0]
            self.assertEqual((page["printed_page"],page["page"]),("2",3))
            self.assertIn("1.1 Cutoff",page["section"])
            new["textbook_ref"] = {"book_id":book["book_id"],"page":3}
            supplement = {"key":"intuition","kind":"aside","text":"补充理解：可以把电容两端看作分压器的输出。"}
            receipt = call("insert_blocks",**args,blocks=[new,supplement])
            args["version"] = receipt["version"]
            call("insert_blocks",**args,blocks=[new,supplement])
        stored = self.v.read(low["note_id"])["blocks"]
        self.assertEqual([b["key"] for b in stored],["formula","reactance","intuition"])
        self.assertIn("书页 2",stored[1]["text"])
        self.assertIn("#page=3",stored[1]["text"])
        self.assertNotIn("教材依据",stored[2]["text"])
        self.assertEqual(self.v.path(high["note_id"]).read_bytes(),untouched)
        with client(self.v) as call:
            self.assertIn("reactance",call("lookup_textbook",course="模电",page=3)["results"][0]["excerpt"])

    def test_page_labels_and_epub(self):
        self.assertEqual(observed_label([],"scan_001.jpg"),("",""))
        labels = {1:("7","扫描"),2:("",""),3:("9","扫描"),4:("",""),5:("18","扫描")}
        self.assertEqual(calibrated_labels(labels)[2][0],"8")
        self.assertEqual(labels[4],("",""))
        ebook = self.root/"intro.epub"
        with zipfile.ZipFile(ebook,"w") as z:
            z.writestr("mimetype","application/epub+zip")
            z.writestr("META-INF/container.xml",'<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
            z.writestr("book.opf",'<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="uid"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Source Book</dc:title><dc:identifier id="uid">local</dc:identifier><dc:language>en</dc:language></metadata><manifest><item id="s" href="section.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="s"/></spine></package>')
            z.writestr("section.xhtml",'<html xmlns="http://www.w3.org/1999/xhtml"><body><h1>Geometry</h1><p>Spherical boundary and tangent plane.</p></body></html>')
        b = textbooks.install(self.v,"几何",ebook)["book"]
        self.assertEqual(b["format"],"EPUB")
        h = textbooks.lookup(self.v,"几何","Spherical")["results"][0]
        self.assertIsNone(h["printed_page"])
        self.assertIn("EPUB 排版位置",h["citation"])

    def test_browser_index_and_original_page_requests(self):
        from browser_bridge import exchange
        b = textbooks.install(self.v,'模拟电路',self.pdf,title='Filter <Theory>')['book']
        server = SimpleNamespace(v=self.v,server_port=self.v.port)
        def get(resource,**headers):
            return exchange(server,{'method':'GET','path':'/textbooks/'+b['book_id']+'/'+resource,'headers':headers})
        index = get('index.html')
        self.assertEqual(index['status'],200)
        html = base64.b64decode(index['body']).decode()
        self.assertIn('Filter &lt;Theory&gt;',html)
        self.assertIn('href="book.pdf#page=3"',html)
        raw = get('book.pdf',Range='bytes=0-11')
        self.assertEqual(raw['status'],206)
        self.assertEqual(base64.b64decode(raw['body']),self.pdf.read_bytes()[:12])
        self.assertEqual(get('book.pdf',Range='bytes=999999999-')['status'],416)

    def test_deepseek_search_and_pdf_attachment_scope(self):
        sent = []
        def respond(req,timeout):
            sent.append(json.loads(req.data))
            data = {"results":[{"url":"https://author.example/","title":"Filter Theory","snippet":"Second edition"}]}
            return Response(req.full_url,json.dumps(data).encode(),"application/json")
        with patch("inkbook.deepseek.urlopen",side_effect=respond):
            rows = search_web("test-key","Filter Theory 2")
        self.assertEqual(rows[0]["source_url"],"https://author.example/")
        self.assertEqual(sent[0]["query"],"Filter Theory 2")
        chat = StudyChat(self.v, lambda *a: None)
        self.assertNotIn("import_textbook",chat.app.tools)
        def use(ident):
            return chat.call_tool({"name":"import_textbook_attachment","arguments":json.dumps({"attachment_id":ident,"course":"电子学"})})
        self.assertIn("error",use(str(self.pdf)))
        result = use(chat.attach(str(self.pdf)))
        self.assertEqual(result["status"],"ready")
        self.assertNotIn("original_path",result["book"])


if __name__=="__main__":
    unittest.main()
