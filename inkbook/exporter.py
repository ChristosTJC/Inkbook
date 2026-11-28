"""Render a frozen note snapshot in a fresh Chromium page, with no HTTP round trip."""
import json
import os
import shutil
import subprocess
from pathlib import Path

from .store import ROOT, require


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
    if note := args.get("note_id"):
        docs = [vault.read(note)]
        if args.get("version"):
            vault.check(docs[0], args["version"])
    else:
        docs = [vault.read(item["id"]) for item in vault.catalog()]
    require(docs, "请先新建一篇笔记")
    node, package = driver()
    spec = {"docs":docs, "assets":vault.assets.as_uri() + "/", "format":fmt,
            "page":int(args.get("page", 1)), "browser":browser_path()}
    result = subprocess.run(
        [node, str(ROOT / "inkbook/render.cjs"), str(package)], input=json.dumps(spec).encode(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=150,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "浏览器未完成导出")
    return result.stdout
