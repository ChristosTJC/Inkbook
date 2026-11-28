"""Portable, read-only preview of the same editable source for a client without local TCP."""
import html
import json
import os
from pathlib import Path
from urllib.parse import quote, urlsplit

from .store import ROOT, atomic, write_lock
from .subjects import notebook_id


def relative_url(path, parent):
    try:
        return quote(Path(os.path.relpath(path, parent)).as_posix(), safe="/.")
    except ValueError:
        return path.as_uri()


def write_note_preview(v, nid):
    note = v.read(nid)
    target = v.root / "previews" / (nid + ".html")
    assets = relative_url(v.assets, target.parent) + "/"
    web = relative_url(ROOT / "web", target.parent) + "/"
    payload = json.dumps({"notes":[note],"assetBase":assets},ensure_ascii=False).replace("<","\\u003c")
    title = html.escape(note["title"])
    document = (f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{title} · 页间</title><link rel="stylesheet" href="{web}vendor/katex.min.css">'
                f'<link rel="stylesheet" href="{web}paper.css"><link rel="stylesheet" href="{web}offline.css"></head>'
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


def save_preview(v, result):
    """Keep a stable file URL for clients which cannot open the local editor."""
    with write_lock(v.root):
        if "chapters" in result and "count" in result and "course" in result:
            book = v.notebook(result["id"])
            target = write_book_preview(v, book["course"], v.catalog(notebook=book["id"]), refresh_notes=True)
        else:
            target = write_note_preview(v, result.get("note_id") or result["id"])
    fragment = urlsplit(result["url"]).fragment
    return {**result, "editor_url":result["url"], "preview_file":str(target),
            "url":target.as_uri() + ("#" + fragment if fragment else "")}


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
