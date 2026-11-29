"""Build a chapter and full-text index against the actual pages of a PDF or EPUB."""
import re
import sqlite3
import unicodedata
from collections import Counter
from contextlib import closing
from html import escape
from pathlib import Path

import pymupdf

from .store import terms
from .textbook_ocr import PageOCR, cached_lines, clean_line


def normalized(text):
    text = unicodedata.normalize("NFKC", clean_line(text))
    return re.sub(r"(?<=\d)\s*[.,，]\s*(?=\d)", ".", text)


def page_lines(page):
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    result = []
    for block in page.get_text("dict", flags=flags)["blocks"]:
        for line in block.get("lines", []):
            t = "".join(span["text"] for span in line["spans"]).strip()
            if t:
                x, y = line["bbox"][:2]
                result.append({"t": t, "x": x / page.rect.width, "y": y / page.rect.height})
    return result


def observed_label(rows, label):
    if label and re.fullmatch(r"(?:\d{1,5}|[ivxlcdmIVXLCDM]{1,8}|[A-Z]-\d{1,4})", label):
        return label, "PDF 页标签"
    candidates = []
    for row in rows:
        if .10 < row["y"] < .90:
            continue
        t = normalized(row["t"]).strip(" —–-·|")
        if re.fullmatch(r"[1-9]\d{0,3}", t):
            candidates.append(t)
        else:
            m = re.search(r"^(\d{1,4})\s*[<《〈]|[>》〉]\s*(\d{1,4})$", t)
            if m:
                candidates.append(m.group(1) or m.group(2))
    if len(set(candidates)) == 1:
        return candidates[0], "页眉页脚"
    return "", ""


def toc_lines(rows, columns):
    for left, right in columns:
        groups = []
        for r in sorted((r for r in rows if left <= r["x"] < right), key=lambda r: r["y"]):
            if not groups or r["y"] - groups[-1][0] > .007:
                groups.append((r["y"], []))
            groups[-1][1].append(r)
        yield [" ".join(normalized(r["t"]) for r in sorted(group, key=lambda r:r["x"]))
               for _, group in groups]


HEADING = re.compile(r"^\s*[*＊]?\s*(第\s*[\d一二三四五六七八九十百]+\s*[章节篇单元]|"
                     r"chapter\s+\d+|\d{1,2}(?:\.\d{1,2}){0,3})[.、) ]*\s*(.{2,95})$", re.I)


def contents_entries(rows, total):
    best = []
    for columns in ([(0, 1.1)], [(0, .5), (.5, 1.1)]):
        entries = []
        for lines in toc_lines(rows, columns):
            partial = ""
            for line in lines:
                if HEADING.match(line):
                    partial = line
                elif partial and len(line) < 72:
                    partial += " " + line
                else:
                    partial = ""
                ending = re.search(r"(?:\s|[.·…•。])(\d{1,4})\s*$", partial)
                if not ending:
                    continue
                body = partial[:ending.start()].strip(" .·…•。灬")
                head = HEADING.match(body)
                if head and re.search(r"[A-Za-z\u3400-\u9fff]", head[2]) and 0 < int(ending[1]) <= total:
                    number, title = head.groups()
                    entries.append((number.count(".") + 1, number + " " + title.strip(), int(ending[1])))
                partial = ""
        # A contents page has several independent numbered entries in reading order.
        ordered = sum(a[2] <= b[2] for a,b in zip(entries, entries[1:]))
        if len(entries) >= 3 and ordered >= (len(entries)-1)*.75 and len(entries) > len(best):
            best = entries
    return best


def calibrated_labels(labels):
    """Bridge nearby independently observed page numbers only when both ends agree."""
    anchors = [(n,int(value)) for n,(value,_) in labels.items() if value.isdecimal() and int(value)>0]
    for (left,a),(right,b) in zip(anchors,anchors[1:]):
        if right-left != b-a or right-left > 65:
            continue
        for n in range(left+1,right):
            if not labels[n][0]:
                labels[n] = (str(a+n-left), "相邻已核页码校准")
    return labels


def words(text):
    return " ".join(sorted(terms(text)))


SECTION_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,3})\s+(.+)$")


def scan_outline(contents, candidates, labels, db):
    by_label = {}
    for n, (label, _) in labels.items():
        if label.isdecimal():
            by_label.setdefault(int(label), []).append(n)
    outline, seen = [], set()
    chapter_numbers = {title.split('.', 1)[0] for _, title, _ in contents if re.match(r'^\d{1,2}\.\d', title)}
    previous = ""
    for level, title, printed in contents:
        pages = by_label.get(printed, [])
        if len(pages) != 1:
            continue
        n = pages[0]
        title = normalized(title).rstrip(' ·,，、…“”')
        numeric = SECTION_NUMBER.match(title)
        if numeric:
            number, name = numeric.groups()
            # A dropped dot can turn 6.2.2 into '62 2'. Restore it only if the
            # previous sibling and the independently scanned body heading agree.
            broken = re.fullmatch(r'(\d{1,2})\s+(\d{1,2})\s+(.+)', title)
            if broken and '.' in previous:
                prefix, last = previous.rsplit('.', 1)
                expected = prefix + '.' + str(int(last) + 1)
                digits, name = ''.join(broken.groups()[:2]), broken[3]
                if expected.replace('.', '') != digits:
                    continue
                body = db.execute('SELECT body FROM pages WHERE n=?', (n,)).fetchone()[0]
                fingerprint = digits + re.sub(r'\W', '', name)[:8]
                if not any(re.sub(r'[\W_]', '', line).startswith(fingerprint) for line in body.splitlines()):
                    continue
                number = expected
            if ('.' not in number and chapter_numbers and number not in chapter_numbers) or re.match(r'^(?:[\d.,]|巧|[LlI]\d\.)', name):
                continue
            if number in seen:
                continue
            if len(name)>3 and name.endswith('一'):
                body = db.execute('SELECT body FROM pages WHERE n=?',(n,)).fetchone()[0]
                joined = re.sub(r'\s','',body)
                compact = re.sub(r'\s','',name)
                if compact not in joined and compact[:-1] in joined:
                    name = name[:-1]
            seen.add(number)
            previous = number
            level, title = number.count('.') + 1, number + ' ' + name
        outline.append((n, level, title, '目录与页码核对'))
    if not outline:
        return candidates
    return outline


def layout_epub(document):
    """Keep an EPUB citation's reading position identical to the indexed page."""
    document.layout(width=540, height=760, fontsize=12)


def build_index(source, directory, cache, *, full_ocr=False):
    epub = source.suffix.lower() == ".epub"
    db = sqlite3.connect(directory / "索引.sqlite3")
    ocr = None
    try:
        db.executescript("""
            CREATE TABLE pages(n INTEGER PRIMARY KEY, label TEXT, basis TEXT, mode TEXT, body TEXT);
            CREATE TABLE sections(n INTEGER, level INTEGER, title TEXT, origin TEXT);
            CREATE INDEX section_page ON sections(n);
            CREATE VIRTUAL TABLE search USING fts5(heading, body);
        """)
        with pymupdf.open(source) as doc:
            if doc.needs_pass or len(doc) == 0:
                raise ValueError("教材有密码或没有可读取的页。")
            if epub:
                layout_epub(doc)
            total = len(doc)
            if total > 12000:
                raise ValueError("单册超过 12000 页，请按实际分册导入。")
            outline = [(n,level,t.strip(),"书签") for level,t,n,*_ in doc.get_toc()
                       if 1 <= n <= total and t.strip()]
            samples = set(range(1, min(42,total)+1)) | set(range(46,total+1,42)) | {total}
            contents, candidates, labels, modes = [], [], {}, Counter()
            for n, page in enumerate(doc,1):
                rows = page_lines(page)
                mode = "原文" if any(r["t"].strip() for r in rows) else "待识别"
                if not rows and not epub and (full_ocr or n in samples or (cache/f"{n}.json").is_file()):
                    if ocr is None:
                        ocr = PageOCR()
                    rows = cached_lines(page, cache, ocr)
                    if rows:
                        mode = "OCR"
                    elif ocr.engine or (cache/f"{n}.json").is_file():
                        mode = "空白或未识别"
                body = "\n".join(normalized(r["t"]) for r in rows)
                labels[n] = ("","") if epub else observed_label(rows, page.get_label())
                if not outline and n <= 64:
                    contents.extend(contents_entries(rows,total))
                if not outline:
                    for row in rows:
                        line = normalized(row["t"])
                        if .09 <= row["y"] <= .76 and len(line) < 66 and re.match(
                                r"^(?:第\s*[\d一二三四五六七八九十]+\s*[章节]|chapter\s+\d+\b|\d{1,2}(?:\.\d{1,2}){1,3}\s+\D)", line, re.I):
                            candidates.append((n, 2, line, "页面标题"))
                db.execute("INSERT INTO pages VALUES(?,?,?,?,?)",(n,*labels[n],mode,body))
                modes[mode] += 1
            calibrated_labels(labels)
            db.executemany("UPDATE pages SET label=?, basis=? WHERE n=?", [(l,b,n) for n,(l,b) in labels.items()])
            if not outline:
                outline = scan_outline(contents, candidates, labels, db)
            outline = sorted(dict.fromkeys(outline), key=lambda s:(s[0],s[1]))
            db.executemany("INSERT INTO sections VALUES(?,?,?,?)",outline)
            cursor = 0
            for n,body in db.execute("SELECT n,body FROM pages ORDER BY n"):
                starts = []
                while cursor < len(outline) and outline[cursor][0] == n:
                    _,lvl,title,_ = outline[cursor]
                    starts.append(title)
                    cursor += 1
                db.execute("INSERT INTO search(rowid,heading,body) VALUES(?,?,?)",
                           (n, words(" ".join(starts)), words(body)))
            db.commit()
            return {"pages":total,"sections":len(outline),"modes":dict(modes),
                    "ocr":ocr.engine if ocr else "", "format":"EPUB" if epub else "PDF"}
    finally:
        db.close()
        if ocr:
            ocr.close()


def section_at(db, page):
    last = db.execute("SELECT n,level,title FROM sections WHERE n<=? ORDER BY n DESC,level DESC,rowid DESC LIMIT 1",
                      (page,)).fetchone()
    if not last:
        return ""
    trail = [last[2]]
    numeric = SECTION_NUMBER.match(last[2])
    if numeric:
        parts = numeric[1].split('.')
        for depth in range(len(parts)-1, 0, -1):
            prefix = '.'.join(parts[:depth]) + ' %'
            parent = db.execute('SELECT title FROM sections WHERE n<=? AND title LIKE ? ORDER BY n DESC LIMIT 1',
                                (last[0],prefix)).fetchone()
            if parent:
                trail.insert(0,parent[0])
        if len(parts) > 1 or last[1] == 1:
            return ' → '.join(trail)
    for level in range(last[1]-1, 0, -1):
        parent = db.execute("SELECT title FROM sections WHERE n<=? AND level=? ORDER BY n DESC,rowid DESC LIMIT 1",
                            (last[0],level)).fetchone()
        if parent:
            trail.insert(0,parent[0])
    return " → ".join(trail)


def around(body, query, limit=240):
    compact = " ".join(body.split())
    where = compact.casefold().find(query.casefold()) if query else 0
    if where < 0:
        where = next((position for t in sorted(terms(query), key=lambda s:(-len(s),s))
                      if (position := compact.casefold().find(t)) >= 0),0)
    start = max(0,where-60)
    return ("…" if start else "") + compact[start:start+limit]


def page_hits(db, query, limit):
    tokens = sorted(terms(query), key=lambda t:(-len(t),t))[:50]
    if not tokens:
        return []
    expression = " OR ".join('"'+t+'"' for t in tokens)
    return [r[0] for r in db.execute(
        "SELECT rowid FROM search WHERE search MATCH ? ORDER BY bm25(search,6,1) LIMIT ?", (expression,limit))]


def index_rows(directory):
    with closing(sqlite3.connect(directory / "索引.sqlite3")) as db:
        return db.execute("SELECT s.n,s.level,s.title,p.label FROM sections s JOIN pages p ON p.n=s.n ORDER BY s.n,s.level,s.rowid").fetchall()


def index_html(directory, info):
    pdf = info['format']=='PDF'
    filename = 'book.'+info['format'].lower()
    location = 'PDF 页' if pdf else 'EPUB 排版位置'
    rows = []
    for n,_,title,label in index_rows(directory):
        href = f'{filename}#page={n}' if pdf else f'page-{n}.pdf'
        target = f'<a href="{href}">{n}</a>'
        rows.append(f'<tr><td>{escape(title)}</td><td>{escape(label or "—")}</td><td>{target}</td></tr>')
    scope = ' · '.join(escape(x) for x in (info['course'],info['grade'],info['edition']) if x)
    title = escape(info['title'])
    return (f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title} · 教材索引</title><style>body{{max-width:54rem;margin:auto;padding:1.5rem;background:#fbf8ef;color:#283b34;'
            f'font:1rem/1.55 system-ui,sans-serif}}a{{color:#305b4b}}table{{border-collapse:collapse;width:100%}}'
            f'th,td{{text-align:left;padding:.4rem;border-bottom:1px solid #d9d9c9}}td+td{{white-space:nowrap}}</style>'
            f'<h1>{title}</h1><p>{scope}</p><p><a href="{filename}">打开原书</a> · <a href="index.md" download>保存 Markdown 索引</a></p>'
            f'<table><thead><tr><th>章、节</th><th>印刷页</th><th>{location}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
            + ('' if rows else '<p>暂无可核对的章节目录。可在学习对话里按正文检索。</p>') + '</html>').encode()


def markdown_index(directory, info):
    rows = index_rows(directory)
    pdf = info["format"] == "PDF"
    out = [f"# {info['title']}", "", " · ".join(x for x in (info["course"],info["grade"],info["edition"],info["author"]) if x),
           "", f"{info['format']} 共 {info['pages']} 页。检索数据与本文件同目录。",
           "", "| 章、节 | 印刷页 | " + ("PDF 页" if pdf else "固定排版位置") + " |", "| --- | --- | --- |"]
    for n,_,title,label in rows:
        title = title.replace("|", "｜").replace("\n"," ")
        link = f"[{n}](原书.pdf#page={n})" if pdf else str(n)
        out.append(f"| {title} | {label or '—'} | {link} |")
    if not rows:
        out.extend(["", "未识别到可靠的章节目录。可按正文检索，或按页打开原书。"])
    out.extend(["", "页码以原书为准。OCR 文字用于定位，公式、上下标与电路标注请核对该页原图。"])
    (directory/"教材索引.md").write_text("\n".join(out)+"\n",encoding="utf-8")
