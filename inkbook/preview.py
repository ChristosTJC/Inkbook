"""Portable, read-only preview of the same editable source for a client without local TCP."""
import html
import json
import os
import re
from pathlib import Path
from urllib.parse import quote, urlsplit

from .store import ROOT, atomic, write_lock
from .subjects import notebook_id
from .lettering import stylesheet


SOURCE_TARGET = re.compile(r'/textbooks/(tb-[0-9a-f]{24})/(book\.(?:pdf|epub)|page-[1-9]\d{0,4}\.pdf)\b')
OLD_EPUB_PAGE = re.compile(
    r'\[教材依据[^\]\n]*?EPUB 排版位置 ([1-9]\d{0,4})\]\('
    r'(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?)?/textbooks/(tb-[0-9a-f]{24})/book\.epub\)')


def relative_url(path, parent):
    try:
        return quote(Path(os.path.relpath(path, parent)).as_posix(), safe="/.")
    except ValueError:
        return path.as_uri()


def textbook_files(v, note, parent):
    """Only carry the books cited on these sheets. Relative links travel with the vault."""
    sources = set()
    for block in note['blocks']:
        text = block.get('text') or block.get('caption','')
        sources.update(SOURCE_TARGET.findall(text))
        for page, book_id in OLD_EPUB_PAGE.findall(text):
            sources.add((book_id, f'page-{page}.pdf'))
    files = {}
    if sources:
        from .textbooks import served_file
        for book_id, name in sources:
            try:
                path = served_file(v, book_id, name)
            except (ValueError, OSError, RuntimeError):
                continue
            if path.is_file():
                files[f'/textbooks/{book_id}/{name}'] = relative_url(path, parent)
    return files


def write_note_preview(v, nid):
    note = v.read(nid)
    target = v.root / "previews" / (nid + ".html")
    assets = relative_url(v.assets, target.parent) + "/"
    web = relative_url(ROOT / "web", target.parent) + "/"
    style = stylesheet(v)
    lettering = (f'<link id="inkbook-lettering" rel="stylesheet" href="{relative_url(style,target.parent)}">'
                 if style.is_file() else "")
    payload = json.dumps({"notes":[note],"assetBase":assets,"textbookFiles":textbook_files(v,note,target.parent)},
                         ensure_ascii=False).replace("<","\\u003c")
    title = html.escape(note["title"])
    document = (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{title} · 页间</title><link rel="stylesheet" href="{web}vendor/katex.min.css">'
                f'<link rel="stylesheet" href="{web}paper.css">{lettering}<link rel="stylesheet" href="{web}offline.css"></head>'
                f'<body><nav id="reader-bar"><strong>{title}</strong><span>阅读快照</span></nav><div id="pages"></div>'
                f'<script type="application/json" id="note-data">{payload}</script>'
                + "".join(f'<script src="{web}{src}"></script>' for src in
                          ("vendor/markdown-it.min.js","vendor/katex.min.js","book.js","offline.js")) + '</body></html>')
    atomic(target, document.encode())
    return target


def write_book_preview(v, course, items, *, refresh_notes=False):
    target = v.root / "previews" / (notebook_id(course) + ".html")
    title = html.escape(course)
    sections = {}
    for item in items:
        note_page = target.parent / (item["id"] + ".html")
        if refresh_notes or not note_page.exists():
            write_note_preview(v, item["id"])
        url = html.escape(relative_url(note_page,target.parent),quote=True)
        sections.setdefault(item["chapter"], []).append(f'<li><a href="{url}">{html.escape(item["title"])}</a></li>')
    toc = "".join(f'<section><h2>{html.escape(chapter)}</h2><ul>{"".join(entries)}</ul></section>'
                  for chapter,entries in sections.items())
    web = relative_url(ROOT / "web",target.parent)
    page = (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{title} · 页间</title>'
            f'<link rel="stylesheet" href="{web}/paper.css"><link rel="stylesheet" href="{web}/offline.css"></head>'
            f'<body><main class="course-snapshot"><h1>{title}</h1>'
            f'<p>{len(sections)} 章 · {len(items)} 篇笔记</p>'
            + (toc or '<p>这本笔记还没有内容。</p>') + '</main></body></html>')
    atomic(target,page.encode())
    return target


def file_receipt(result, target):
    fragment = urlsplit(result["url"]).fragment
    base = target.as_uri()
    local = {**result, "editor_url":result["url"], "preview_file":str(target),
             "url":base + ("#" + fragment if fragment else "")}
    if "matches" in result:
        local["matches"] = [{**m, "editor_url":m["url"], "url":base+"#"+m["block"]}
                            for m in result["matches"]]
    return local


def save_preview(v, result):
    """Keep a stable file URL for clients which cannot open the local editor."""
    with write_lock(v.root):
        if isinstance(result,list):
            receipts = []
            renderer_updated = Path(__file__).stat().st_mtime_ns
            for row in result:
                target = v.root/"previews"/(row["id"]+".html")
                updated = max(renderer_updated,v.path(row["id"]).stat().st_mtime_ns)
                if not target.is_file() or target.stat().st_mtime_ns < updated:
                    target = write_note_preview(v,row["id"])
                receipts.append(file_receipt(row,target))
            return receipts
        if "chapters" in result and "count" in result and "course" in result:
            book = v.notebook(result["id"])
            target = write_book_preview(v, book["course"], v.catalog(notebook=book["id"]), refresh_notes=True)
        else:
            target = write_note_preview(v, result.get("note_id") or result["id"])
    return file_receipt(result,target)


def refresh_cached_previews(v, note_id, courses):
    """Called under the note write lock. Update only files issued to a reader."""
    directory = v.root / "previews"
    if (directory / (note_id + ".html")).is_file():
        write_note_preview(v, note_id)
    changed = {notebook_id(course): course for course in courses}
    changed = {key: name for key, name in changed.items() if (directory / (key + ".html")).is_file()}
    if changed:
        catalog = v.catalog()
        for key, course in changed.items():
            entries = [note for note in catalog if notebook_id(note["course"]) == key]
            write_book_preview(v, course, entries)
