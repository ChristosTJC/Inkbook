"""Portable, read-only preview of the same editable source for a client without local TCP."""
import html
import json
import os
from pathlib import Path
from urllib.parse import quote, urlsplit

from .store import ROOT, atomic


def relative_url(path, parent):
    try:
        return quote(Path(os.path.relpath(path, parent)).as_posix(), safe="/.")
    except ValueError:
        return path.as_uri()


def save_preview(v, result):
    nid = result.get("note_id") or result["id"]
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
    fragment = urlsplit(result["url"]).fragment
    return {**result,"editor_url":result["url"],"preview_file":str(target),
            "url":target.as_uri() + ("#" + fragment if fragment else "")}
