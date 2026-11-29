"""Private, course- and grade-scoped source books. An install publishes a complete folder."""
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

import pymupdf

from . import textbook_sources as sources
from .store import atomic, require, string, write_lock
from .textbook_index import around, build_index, layout_epub, markdown_index, page_hits, section_at, words
from .textbook_ocr import PageOCR, cached_lines


def component(value):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")[:54]
    if (cleaned != value or not cleaned or
            re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?",cleaned,re.I)):
        cleaned = (cleaned or "课程")+"-"+hashlib.sha256(value.encode()).hexdigest()[:9]
    return cleaned


def read_json(path, default=None):
    return json.loads(path.read_bytes()) if path.is_file() else default


def save_json(path, value):
    atomic(path,(json.dumps(value,ensure_ascii=False,indent=2)+"\n").encode())


def course_book(v, course, create=False):
    try:
        return v.notebook(course)
    except ValueError as error:
        if not create or not str(error).startswith("找不到课程本"):
            raise
        return v.create_notebook(course)


def base(v, book):
    return v.root/"课程"/component(book["course"])/"教材"


def scope(v,book,grade):
    return base(v,book)/("年级-"+component(grade.strip()) if grade and grade.strip() else "通用")


def grades(v, book):
    return [read_json(p)["grade"] for p in sorted(base(v,book).glob("*/课程教材.json"))]


def choose_grade(v,book,grade):
    if grade is not None:
        if not isinstance(grade,str) or len(grade) > 100:
            raise ValueError("请使用简短的年级或学期名称")
        return grade.strip()
    choices = grades(v,book)
    if len(choices)>1:
        raise ValueError("本科有多套教材，请指定年级或学期："+"、".join(g or "通用（空字符串）" for g in choices))
    return choices[0] if choices else ""


def entries(folder):
    return [(p.parent,read_json(p)) for p in sorted(folder.glob("*/书目信息.json"))
            if not p.parent.name.startswith(".")]


def book_route(meta, page=None):
    base_url = '/textbooks/' + meta['book_id'] + '/'
    if page is None:
        return base_url + 'book.' + meta['format'].lower()
    if meta['format'] == 'PDF':
        return f'{base_url}book.pdf#page={page}'
    return f'{base_url}page-{page}.pdf'


def public_info(v, directory, meta):
    suffix = meta["format"].lower()
    return {**meta,"original_path":str(directory/("原书."+suffix)),"index_path":str(directory/"教材索引.md"),
            "url":f"http://127.0.0.1:{v.port}"+book_route(meta)}


def list_books(v, course):
    book = course_book(v,course)
    return {"course":book["course"],"books":[public_info(v,d,m) for g in grades(v,book)
                                              for d,m in entries(scope(v,book,g))]}


def file_kind(path):
    require(path.is_file() and 0<path.stat().st_size<=sources.MAX_BOOK,"教材文件不存在、为空或超过 512 MiB")
    with path.open("rb") as f:
        head = f.read(1024)
    if b"%PDF-" in head:
        return "pdf"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z:
                require(len(z.infolist())<=30000 and sum(i.file_size for i in z.infolist())<=2_000_000_000,
                        "EPUB 展开后过大")
                if z.getinfo("mimetype").file_size<100 and z.read("mimetype").strip()==b"application/epub+zip":
                    return "epub"
        except (KeyError,zipfile.BadZipFile):
            pass
    raise ValueError("取得的文件不是完整的 PDF 或 EPUB，可能是登录页或在线预览。")


def digest_of(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while piece := f.read(1024*1024):
            digest.update(piece)
    return digest.hexdigest()


def record_profile(folder, grade, **changes):
    with write_lock(folder):
        path = folder/"课程教材.json"
        data = read_json(path,{"grade":grade})
        data.update(changes)
        save_json(path,data)


def install(v,course,path,*,grade=None,title="",edition="",author="",isbn="",source_url="",access="用户提供的原书",
            full_ocr=False):
    book = course_book(v,course,True)
    grade = choose_grade(v,book,grade)
    folder = scope(v,book,grade)
    folder.mkdir(parents=True,exist_ok=True)
    path = Path(path).expanduser().resolve()
    ext = file_kind(path)
    title = string(title or path.stem,"教材书名",240).strip()
    digest = digest_of(path)
    book_id = "tb-"+digest[:24]
    previous = next(((d,m) for d,m in entries(folder) if m["book_id"]==book_id),None)
    if previous and not full_ocr:
        record_profile(folder,grade,selected=book_id,wanted={})
        return {"status":"ready","book":public_info(v,*previous)}
    dest = previous[0] if previous else folder/(component(title)+"-"+digest[:10])
    with tempfile.TemporaryDirectory(prefix=".准备-",dir=folder) as tmp:
        stage = Path(tmp)/"edition"
        stage.mkdir()
        original = stage/("原书."+ext)
        shutil.copyfile(path,original)
        require(digest_of(original)==digest,"原书在复制时发生更改，请重试")
        summary = build_index(original,stage,v.root/"教材缓存"/digest,full_ocr=full_ocr)
        meta = {"book_id":book_id,"sha256":digest,"course":book["course"],"grade":grade,"title":title,
                "edition":edition,"author":author,"isbn":[isbn] if isbn else [],"source_url":source_url,
                "access":access,**summary}
        if previous:
            meta = {**previous[1],**summary}
        markdown_index(stage,meta)
        save_json(stage/"书目信息.json",meta)
        with write_lock(folder):
            concurrent = next(((d,m) for d,m in entries(folder) if m["book_id"]==book_id),None)
            if concurrent:
                dest,existing = concurrent
                if full_ocr:
                    for name in ("索引.sqlite3","教材索引.md","书目信息.json"):
                        os.replace(stage/name,dest/name)
                else:
                    meta = existing
            else:
                stage.rename(dest)
            profile = read_json(folder/"课程教材.json",{"grade":grade})
            save_json(folder/"课程教材.json",{**profile,"selected":book_id,"wanted":{}})
    return {"status":"ready","book":public_info(v,dest,meta)}


def download_book(v,course,title,source_url,download_url="",*,grade=None,edition="",author="",isbn="",
                  registered=False,access="经核对的出版社、作者或开放馆藏入口"):
    url = download_url if registered else sources.official_file(source_url,download_url)
    with tempfile.TemporaryDirectory(prefix="inkbook-textbook-") as tmp:
        saved = Path(tmp)/"download"
        sources.download(url,saved)
        kind = file_kind(saved)
        saved = saved.rename(saved.with_suffix('.'+kind))
        with pymupdf.open(saved) as document:
            if document.needs_pass or not len(document):
                raise ValueError('下载的教材已加密或为空')
            metadata = document.metadata or {}
            cover = document[0].get_text()[:5000]
            headings = [t.strip() for t in cover.splitlines()[:16]]
            edition_lines = [t for t in headings if not re.search(r'available|also see|参见|已出版|即将出版',t,re.I)]
            declared = next((versions for line in edition_lines if (versions:=sources.stated_editions(line))),
                            sources.stated_editions(metadata.get('title') or ''))
            if edition and declared and sources.edition_key(edition) not in declared:
                raise ValueError('原书封面标注的版次与指定教材不同，请核对来源')
            if any(re.fullmatch(r'(?i)(?:preview|sample(?: chapter)?|excerpt|试读|样章|试读样章)',t) for t in headings):
                raise ValueError('原书封面标注为试读或样章')
            catalog_title = metadata.get('title') or ''
            if (catalog_title and len(sources.plain(catalog_title))>3 and
                    sources.plain(catalog_title) in sources.plain(cover) and
                    sources.plain(title) not in sources.plain(catalog_title+' '+cover)):
                raise ValueError('文件书名与指定教材不同，请核对来源')
        return install(v,course,saved,grade=grade,title=title,edition=edition,author=author,isbn=isbn,
                       access=access,source_url=source_url)


def loose_files(v,book,grade,include_shared=False):
    folder = scope(v,book,grade)
    dirs = [folder]
    if not grade or include_shared:
        dirs.append(base(v,book))
    external = os.environ.get("INKBOOK_COURSE_DIR")
    if external:
        for name in (book["course"],*book["aliases"]):
            path = Path(external).expanduser() / component(name)
            if grade:
                if include_shared:
                    dirs.extend([path, path/'教材'])
                path = path / component(grade)
            dirs.extend([path, path/"教材"])
    return sorted({p.resolve() for d in dirs if d.is_dir() for p in d.iterdir()
                   if p.is_file() and p.suffix.lower() in (".pdf",".epub")})


def local_match(path, title, edition, author, isbn):
    def agrees(text):
        compact = sources.plain(text)
        editions = sources.stated_editions(text)
        return ((not title or sources.plain(title) in compact) and
                (not edition or sources.edition_key(edition) in editions) and
                (not author or all(sources.plain(a) in compact for a in re.split(r'[、，,;&]',author))) and
                (not isbn or sources.plain(isbn) in compact))
    if agrees(path.stem):
        return True
    try:
        file_kind(path)
        with pymupdf.open(path) as doc:
            if doc.needs_pass:
                return False
            pages = [doc[n].get_text()[:6000] for n in range(min(5,len(doc)))]
            meta = doc.metadata or {}
            evidence = '\n'.join([path.stem,meta.get('title') or '',meta.get('author') or '',*pages])
            return agrees(evidence)
    except (ValueError, RuntimeError, OSError):
        return False


def prepare(v,course,grade=None,title="",edition="",author="",isbn="",refresh=False,web_search=None):
    book = course_book(v,course,True)
    grade = choose_grade(v,book,grade)
    folder = scope(v,book,grade)
    profile = read_json(folder/"课程教材.json",{})
    found = entries(folder)
    wanted = dict(title=title,edition=edition,author=author,isbn=isbn)
    if not any(wanted.values()) and profile.get("wanted"):
        wanted = profile["wanted"]
        title,edition,author,isbn = (wanted.get(k,"") for k in ("title","edition","author","isbn"))
    elif any(wanted.values()) and wanted != profile.get("wanted"):
        record_profile(folder,grade,wanted=wanted)
    for d,m in found:
        if (not any(wanted.values()) and m["book_id"]==profile.get("selected")) or sources.matches(m,**wanted):
            if m["book_id"]!=profile.get("selected"):
                record_profile(folder,grade,selected=m["book_id"])
            return {"status":"ready","book":public_info(v,d,m)}
    local = loose_files(v,book,grade,include_shared=bool(isbn or (title and edition)))
    suitable = [p for p in local if local_match(p,title,edition,author,isbn)]
    if len(suitable)==1:
        return install(v,course,suitable[0],grade=grade,title=title,edition=edition,author=author,isbn=isbn)
    if len(suitable)>1:
        return {"status":"choose_local","course":book["course"],"grade":grade,"files":[p.name for p in suitable],
                "message":"科目文件夹有多份教材，请核对书名、作者或版次。"}
    query = " ".join(x for x in (title or book["course"],edition,author,isbn,grade) if x)
    signature = json.dumps(wanted,ensure_ascii=False)
    cached = profile.get("lookup",{})
    if not refresh and cached.get("key")==signature and time.time()<cached.get("until",0):
        return cached["result"]
    candidates = [x for x in sources.KNOWN if sources.matches(x,**wanted)]
    errors = []
    if os.environ.get("INKBOOK_TEXTBOOK_OFFLINE") == "1":
        errors.append("当前使用离线教材模式")
    elif not (len(candidates)==1 and (edition or isbn)):
        try:
            candidates.extend(sources.search_catalog(query))
        except (ValueError,OSError,KeyError) as e:
            errors.append("书目检索未完成："+str(e))
        if web_search:
            try:
                candidates.extend(web_search((query+" 教材 出版社 作者 完整电子书 PDF EPUB")[:128]))
            except (ValueError,OSError,KeyError) as e:
                errors.append("网页检索未完成："+str(e))
    unique = {c.get("source_url"):c for c in reversed(candidates) if c.get("source_url")}
    candidates = list(reversed(unique.values()))
    exact = [c for c in candidates if sources.matches(c,**wanted)]
    downloadable = [c for c in exact if c.get("download_url")]
    if (os.environ.get("INKBOOK_TEXTBOOK_OFFLINE") != "1" and len(downloadable)==1 and
            (isbn or len(exact)==1 and (edition or downloadable[0] not in sources.KNOWN))):
        c = downloadable[0]
        try:
            return download_book(v,course,c["title"],c["source_url"],c["download_url"],grade=grade,
                                 edition=c.get("edition",""),author=c.get("author",""),
                                 isbn=isbn or next(iter(c.get("isbn",[])),""),registered=True,access=c["access"])
        except (ValueError,OSError,RuntimeError) as e:
            errors.append("已找到来源，但下载或索引未完成："+str(e))
    status = "choose_source" if candidates else ("search_unavailable" if errors else "no_download")
    result = {"status":status,"course":book["course"],"grade":grade,"query":query,"candidates":candidates[:12],
              "local_options":[p.name for p in local[:12]],"errors":errors,
              "message":"核对教材全名、版次及官方全文入口。仅有书目或在线试读时，先按讨论记笔记并标明教材待核。"}
    record_profile(folder,grade,lookup={"key":signature,"result":result,"until":time.time()+(300 if errors else 7*86400)})
    return result


def lookup(v,course,query="",*,grade=None,book_id="",page=None,limit=5):
    book = course_book(v,course)
    grade = choose_grade(v,book,grade)
    folder = scope(v,book,grade)
    selected = book_id or read_json(folder/"课程教材.json",{}).get("selected")
    pair = next(((d,m) for d,m in entries(folder) if m["book_id"]==selected),None)
    if not pair:
        return {"status":"needs_textbook","course":book["course"],"grade":grade,"results":[]}
    d,m = pair
    require(1<=limit<=15,"每次可取 1 至 15 项")
    if page is not None:
        require(isinstance(page,int) and not isinstance(page,bool) and 1<=page<=m["pages"],"教材页码超出范围")
    else:
        string(query,"教材检索词",400)
    results = []
    with closing(sqlite3.connect(d/"索引.sqlite3")) as db:
        for n in ([page] if page is not None else page_hits(db,query,limit)):
            label,basis,mode,body = db.execute("SELECT label,basis,mode,body FROM pages WHERE n=?",(n,)).fetchone()
            if page is not None and mode=="待识别" and m["format"]=="PDF":
                with pymupdf.open(d/"原书.pdf") as doc, PageOCR() as o:
                    rows = cached_lines(doc[n-1],v.root/"教材缓存"/m["sha256"],o)
                    if rows:
                        mode,body = "OCR","\n".join(r["t"] for r in rows)
                        db.execute("UPDATE pages SET mode=?,body=? WHERE n=?",(mode,body,n))
                        db.execute("UPDATE search SET body=? WHERE rowid=?",(words(body),n))
                        db.commit()
            section = section_at(db,n)
            location = ("PDF 第 "+str(n)+" 页" if m["format"]=="PDF" else "EPUB 排版位置 "+str(n))
            cite = "，".join(x for x in ("《"+m["title"]+"》",m["edition"],section,
                                    "书页 "+label if label else "",location) if x)
            results.append({"page":n,"printed_page":label or None,"printed_basis":basis,"section":section,
                            "extraction":mode,"excerpt":around(body,query,1500 if page is not None else 240),
                            "citation":cite,"url":f"http://127.0.0.1:{v.port}"+book_route(m,n)})
    return {"status":"ready","book_id":selected,"course":book["course"],"grade":grade,"results":results}


def local_page_links(v, result):
    """Offer an actual on-disk page when a chat client cannot start the reading server."""
    for hit in result['results']:
        url = urlsplit(hit['url'])
        source = served_file(v,result['book_id'],url.path.rsplit('/',1)[-1])
        if source.is_file():
            hit['file_url'] = source.as_uri() + ('#'+url.fragment if url.fragment else '')
            if os.environ.get('INKBOOK_PREVIEW')=='file':
                hit['editor_url'], hit['url'] = hit['url'], hit['file_url']
    return result


def epub_page_copy(directory, position):
    target = directory / '排版页' / f'page-{position}.pdf'
    if target.is_file():
        return target
    with write_lock(target.parent):
        if not target.is_file():
            data = io.BytesIO()
            with pymupdf.open(directory / '原书.epub') as doc, pymupdf.DocumentWriter(data) as writer:
                layout_epub(doc)
                page = doc[position-1]
                device = writer.begin_page(page.rect)
                # Write just this reflowed page, preserving selectable text, vectors and illustrations.
                mu = pymupdf.mupdf
                mu.fz_run_page(page.this, device.this, mu.FzMatrix(), mu.FzCookie())
                writer.end_page()
            atomic(target, data.getvalue())
    return target


def served_file(v,book_id,filename):
    page_request = re.fullmatch(r'page-([1-9]\d{0,4})\.pdf',filename)
    require(re.fullmatch(r"tb-[0-9a-f]{24}",book_id) and (page_request or filename in ("book.pdf","book.epub","index.md")),"教材地址无效")
    for path in (v.root/"课程").glob("*"+"/教材/*/*/书目信息.json"):
        if path.parent.name.startswith(".") or not path.parent.name.endswith(book_id[3:13]):
            continue
        m = read_json(path)
        if m["book_id"]==book_id:
            if page_request:
                position = int(page_request[1])
                require(m['format']=='EPUB' and position<=m['pages'], '该教材没有此 EPUB 排版位置')
                return epub_page_copy(path.parent, position)
            target = path.parent / ("教材索引.md" if filename=="index.md" else "原书."+m["format"].lower())
            require(filename=="index.md" or filename.endswith("."+m["format"].lower()),"教材格式不符")
            return target
    raise ValueError("找不到此教材")
