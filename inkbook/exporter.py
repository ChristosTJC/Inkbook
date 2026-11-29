"""Render a frozen note snapshot in a fresh Chromium page, with no HTTP round trip."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .store import ROOT, require
from .lettering import stylesheet


def driver():
    try:
        from playwright._impl._driver import compute_driver_executable
    except ImportError as exc:
        raise ValueError("请先运行 python -m pip install -r requirements.txt") from exc
    node, cli = compute_driver_executable()
    return str(node), Path(cli).parent


def browser_path():
    custom = os.environ.get("INKBOOK_BROWSER")
    if custom:
        require(Path(custom).is_file(), "INKBOOK_BROWSER 指向的浏览器不存在")
        return custom
    _, package = driver()
    catalog = json.loads((package / "browsers.json").read_bytes())
    revision = next(b["revision"] for b in catalog["browsers"] if b["name"] == "chromium-headless-shell")
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH") == "0":
        caches = [package / ".local-browsers"]
    else:
        caches = [Path.home() / "AppData/Local/ms-playwright", Path.home() / ".cache/ms-playwright",
                  Path.home() / "Library/Caches/ms-playwright"]
        if custom_cache := os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
            caches.insert(0, Path(custom_cache))
    names = {"chrome-headless-shell.exe", "headless_shell.exe", "headless_shell", "chrome-headless-shell"}
    for cache in caches:
        folder = cache / ("chromium_headless_shell-" + revision)
        if folder.is_dir():
            if match := next((p for p in folder.rglob("*") if p.name in names and p.is_file()), None):
                return str(match)
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
        if found := shutil.which(name):
            return found
    for name in (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                 r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
                 r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
        if (p := Path(os.path.expandvars(name))).is_file():
            return str(p)
    return None


def export_bytes(vault, args):
    fmt = args.get("format", "pdf")
    require(fmt in ("pdf", "png"), "请选择 PDF 或 PNG")
    book = None
    for key in ("notebook", "course"):
        if key in args:
            selected = vault.notebook(args[key])
            require(book is None or book["id"] == selected["id"], "指定的两项课程范围不一致，请选择同一个课程本")
            book = selected

    if args.get("note_id") is not None:
        note = vault.read(args["note_id"])
        require(book is None or vault.info(note)["notebook_id"] == book["id"], "所选笔记不在指定的课程本中")
        if args.get("version"):
            vault.check(note, args["version"])
        docs = [note]
        scope, title = "note", f"{note['title']} · {note['course']}"
    else:
        items = vault.catalog(notebook=book["id"]) if book else vault.catalog()
        if book:
            require(items, f"《{book['course']}》还是空本，请先添加一篇笔记")
        else:
            require(items, "请先新建一篇笔记")
        docs = [vault.read(item["id"]) for item in items]
        if book:
            require(all(vault.info(note)["notebook_id"] == book["id"] for note in docs),
                    "课程目录刚刚发生变动，请重新导出这本笔记")
        scope, title = ("notebook", book["course"]) if book else ("all", "全部课程笔记")

    node, package = driver()
    style = stylesheet(vault)
    spec = {"docs":docs, "assets":vault.assets.as_uri() + "/", "format":fmt,
            "lettering":style.as_uri() if style.is_file() else None,
            "bookOrigin":f"http://127.0.0.1:{vault.port}",
            "page":int(args.get("page", 1)), "browser":browser_path(),
            "scope":scope, "title":title + " · 页间"}
    result = subprocess.run(
        [node, str(ROOT / "inkbook/render.cjs"), str(package)], input=json.dumps(spec).encode(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=150,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "浏览器未完成导出")
    return result.stdout
