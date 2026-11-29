"""Course preparation shared by learning clients. Manual Markdown editing stays available."""
from . import textbooks


class TextbookSession:
    def __init__(self, vault, web_search=None):
        self.vault = vault
        self.web_search = web_search
        self.active = {}
        self.read_pages = {}

    def prepare(self, course, grade=None, **identity):
        name = textbooks.course_book(self.vault,course,True)["course"]
        if grade is not None:
            self.active[name] = grade
        return textbooks.prepare(self.vault,name,self.active.get(name),web_search=self.web_search,**identity)

    def lookup(self,course,query="",grade=None,book_id="",page=None,limit=5):
        name = textbooks.course_book(self.vault,course)["course"]
        grade = grade if grade is not None else self.active.get(name)
        result = textbooks.lookup(self.vault,name,query,grade=grade,book_id=book_id,page=page,limit=limit)
        if page is not None and result["results"]:
            self.read_pages.setdefault((name,result["grade"],result["book_id"]),set()).add(page)
        return result

    def before_write(self, course, grade, query, references=False):
        ready = self.prepare(course,grade)
        if ready["status"]!="ready":
            return None,ready["status"]
        m = ready["book"]
        if query and not references:
            hits = self.lookup(course,query[:360],m["grade"],m["book_id"],limit=3)
            read = self.read_pages.get((m["course"],m["grade"],m["book_id"]),set())
            if hits["results"] and not any(hit["page"] in read for hit in hits["results"]):
                return {**hits,"status":"read_textbook_first",
                        "message":"请先调用 lookup_textbook 读取候选实际页，再按教材用语保存。"}, "ready"
        return None,"ready"

    def cited_blocks(self,course,grade,blocks):
        rendered = []
        for new in blocks:
            item = dict(new) if isinstance(new,dict) else new.model_dump(exclude_none=True)
            ref = item.pop("textbook_ref",None)
            if ref:
                selected = self.prepare(course,grade)
                if selected['status']!='ready' or selected['book']['book_id']!=ref['book_id']:
                    raise ValueError('引用不是当前课程和年级所选的教材版本，请重新核对原书')
                result = self.lookup(course,book_id=ref["book_id"],page=ref["page"],grade=grade)
                if not result["results"]:
                    raise ValueError("教材引用与当前课程或年级不匹配")
                hit = result["results"][0]
                if not hit["excerpt"]:
                    raise ValueError("此页暂时没有可核对的文字，请先核对原页或把说明标为补充。")
                citation = hit["citation"].replace("[","［").replace("]","］")
                book = selected["book"]
                link = "[教材依据 · "+citation+"]("+textbooks.book_route(book,ref["page"])+")"
                if book["format"]=="EPUB":
                    link += " · [打开 EPUB 原书]("+textbooks.book_route(book)+")"
                field = "caption" if item.get("kind")=="image" else "text"
                item[field] = (item.get(field,"")+"\n\n"+link).strip()
            rendered.append(item)
        return rendered


def register_textbooks(app, session, importer):
    @app.register
    def prepare_textbook(course:str,grade:str|None=None,title:str="",edition:str="",author:str="",
                         isbn:str="",refresh:bool=False)->dict:
        """Before recording a new course or grade, find the student's local book or search online for the specified edition. Pass known identity. Returns authentic sources or a short list to verify."""
        return session.prepare(course,grade,title=title,edition=edition,author=author,isbn=isbn,refresh=refresh)

    @app.register
    def lookup_textbook(course:str,query:str="",grade:str|None=None,book_id:str="",page:int|None=None,limit:int=5)->dict:
        """Search actual book headings and page text. Pass a returned physical page to read it and obtain a verified citation. OCR, printed page and PDF page are labeled separately."""
        result = session.lookup(course,query,grade,book_id,page,limit)
        return textbooks.local_page_links(session.vault,result) if page is not None else result

    @app.register
    def download_textbook(course:str,title:str,source_url:str,download_url:str="",grade:str|None=None,
                          edition:str="",author:str="",isbn:str="")->dict:
        """After checking book identity, archive a complete PDF/EPUB offered by the publisher, author or open repository. source_url is the official landing page. If it offers several files, pass the exact linked download URL. Online previews are not full books."""
        return textbooks.download_book(session.vault,course,title,source_url,download_url,grade=grade,
                                       edition=edition,author=author,isbn=isbn)

    def import_textbook(course:str,path:str,title:str="",grade:str|None=None,edition:str="",author:str="",
                        isbn:str="",full_ocr:bool=False)->dict:
        """Import the local PDF/EPUB supplied by the student. Optional full_ocr builds a complete text index for a scanned book."""
        return textbooks.install(session.vault,course,path,grade=grade,title=title,edition=edition,
                                 author=author,isbn=isbn,full_ocr=full_ocr)
    app.register(importer or import_textbook)
