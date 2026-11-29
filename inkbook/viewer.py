import hashlib
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler

from .api import dispatch
from .exporter import export_bytes
from .lettering import stylesheet
from .store import ROOT, Conflict, require

WEB = ROOT/"web"
# Bump when the web UI needs a new backend contract. Older viewers omit this field.
VIEWER_API_VERSION = 2
local_http = build_opener(ProxyHandler({}))


class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,vault):
        super().__init__(("127.0.0.1",vault.port),Handler)
        self.v=vault
        self.v.port=self.server_port
        self.render_slots=threading.BoundedSemaphore(2)

    def export(self,args):
        with self.render_slots:
            return export_bytes(self.v, args)


class Handler(BaseHTTPRequestHandler):
    server_version="Inkbook/1"
    def log_message(self,*args):
        pass

    def reply(self,status,data=b"",mime="application/json; charset=utf-8",download=None):
        if not isinstance(data,bytes):
            data=json.dumps(data,ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store" if mime.startswith(("application/json","text/html")) else "private, max-age=0")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if download:
            self.send_header("Content-Disposition",f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(data)

    def allowed(self,write=False):
        hosts={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
        origin=self.headers.get("Origin")
        ok=self.headers.get("Host") in hosts and (not origin or origin in {"http://"+h for h in hosts})
        if write:
            ok=ok and self.headers.get("Content-Type","").partition(";")[0]=="application/json" and self.headers.get("X-Inkbook")=="1"
        if not ok:
            self.reply(403,{"error":"请从本机笔记本打开"})
        return ok

    def textbook_file(self, path):
        from .textbooks import served_file
        parts = path.split("/")
        require(len(parts)==4,"教材地址无效")
        if parts[3]=='index.html':
            from .textbook_index import index_html
            directory = served_file(self.server.v,parts[2],'index.md').parent
            info = json.loads((directory/'书目信息.json').read_bytes())
            return self.reply(200,index_html(directory,info),'text/html; charset=utf-8')
        target = served_file(self.server.v,parts[2],parts[3])
        mime = {".pdf":"application/pdf",".epub":"application/epub+zip",".md":"text/plain; charset=utf-8"}[target.suffix]
        size = target.stat().st_size
        start, end = 0, size-1
        requested = self.headers.get("Range")
        if requested:
            m = re.fullmatch(r"bytes=(\d*)-(\d*)",requested)
            if m and (m[1] or m[2]):
                if m[1]:
                    start = int(m[1])
                    end = min(end,int(m[2])) if m[2] else end
                else:
                    start = max(0,size-int(m[2]))
            if not m or not (m[1] or m[2]) or not 0 <= start <= end < size:
                self.send_response(416)
                self.send_header("Content-Range",f"bytes */{size}")
                self.end_headers()
                return
        self.send_response(206 if requested else 200)
        self.send_header("Content-Type",mime)
        self.send_header("Accept-Ranges","bytes")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(end-start+1))
        if requested:
            self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        self.end_headers()
        with target.open("rb") as f:
            f.seek(start)
            remaining=end-start+1
            while remaining:
                chunk=f.read(min(256*1024,remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining-=len(chunk)

    def do_GET(self):
        if not self.allowed():
            return
        path=urlsplit(self.path).path
        try:
            if path=="/api/status":
                return self.reply(200,{"name":"inkbook","vault":vault_id(self.server.v),"api_version":VIEWER_API_VERSION})
            if path=="/lettering.css":
                file = stylesheet(self.server.v)
                return self.reply(200, file.read_bytes() if file.is_file() else b"", "text/css; charset=utf-8")
            if path.startswith("/textbooks/"):
                return self.textbook_file(path)
            if path.startswith("/assets/"):
                target=self.server.v.asset_path(path[8:])
            else:
                if path=="/":
                    path="/index.html"
                target=(WEB/path.lstrip("/")).resolve()
                require(WEB in target.parents and target.is_file(),"文件不存在")
            mime={".js":"text/javascript; charset=utf-8",".svg":"image/svg+xml",".woff2":"font/woff2"}.get(target.suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.reply(200,target.read_bytes(),mime)
        except (ValueError,OSError) as exc:
            self.reply(404,{"error":str(exc)})

    def do_POST(self):
        if not self.allowed(write=True):
            return
        try:
            size=int(self.headers.get("Content-Length","0"))
            require(0<size<=30_000_000,"请求大小无效")
            args=json.loads(self.rfile.read(size))
            require(isinstance(args,dict),"请求体应为 JSON 对象")
            path=urlsplit(self.path).path
            require(path.startswith("/api/"),"未知请求")
            name=path[5:]
            if name=="export":
                fmt=args.get("format","pdf")
                data=self.server.export(args)
                return self.reply(200,data,"application/pdf" if fmt=="pdf" else "image/png","inkbook."+fmt)
            self.reply(200,dispatch(self.server.v,name,args,local=False))
        except Conflict as exc:
            self.reply(409,{"error":str(exc)})
        except (ValueError,TypeError,KeyError,OSError) as exc:
            self.reply(400,{"error":str(exc)})
        except Exception as exc:
            self.reply(500,{"error":"操作未完成："+str(exc)})


def vault_id(v):
    return hashlib.sha256(os.path.normcase(str(v.root)).encode()).hexdigest()[:20]


def _viewer_state(v, port):
    origin = f"http://127.0.0.1:{port}"
    try:
        with local_http.open(origin + "/api/status", timeout=.7) as reply:
            info = json.load(reply)
    except HTTPError:
        return "occupied"
    except URLError as exc:
        if isinstance(exc.reason, PermissionError):
            raise RuntimeError("客户端限制访问本机端口") from exc
        if isinstance(exc.reason, ConnectionRefusedError):
            return "free"
    except (OSError, ValueError, HTTPException):
        pass
    else:
        if not isinstance(info, dict) or info.get("name") != "inkbook" or info.get("vault") != vault_id(v):
            return "occupied"
        return "ready" if info.get("api_version") == VIEWER_API_VERSION else "outdated"
    # On Windows even an unused loopback port can time out before TCP reports refusal.
    try:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    except OSError:
        return "occupied"
    return "free"


def _start_viewer(v, port):
    args = [sys.executable, "-X", "utf8", str(ROOT / "notebook.py"), "--vault", str(v.root), "--port", str(port), "serve"]
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
    for _ in range(50):
        time.sleep(.1)
        state = _viewer_state(v, port)
        if state != "free":
            return state
        if process.poll() is not None:
            break
    raise RuntimeError(f'预览服务未能启动。运行 python notebook.py --vault "{v.root}" --port {port} serve 查看原因。')


def ensure_viewer(v):
    preferred = v.port
    require(1 <= preferred <= 65535, "请选择 1 到 65535 之间的本机预览端口")
    attempts = 8
    step = 1 if preferred + attempts - 1 <= 65535 else -1
    for offset in range(attempts):
        port = preferred + step * offset
        state = _viewer_state(v, port)
        if state == "free":
            state = _start_viewer(v, port)
        if state == "ready":
            v.port = port
            return f"http://127.0.0.1:{port}"
        if offset == 0 and state == "occupied":
            raise RuntimeError(f"端口 {port} 已被其他服务或笔记目录占用。请另设 INKBOOK_PORT。")
        # A resident viewer for this vault can serve today's JS with yesterday's Python.
        # Leave it running and look for a compatible viewer on a predictable nearby port.
    raise RuntimeError("旧版笔记服务仍在运行，附近的端口已被占用。请另设 INKBOOK_PORT。")


def _update_preview_links(result, previous, origin):
    rows = result if isinstance(result, list) else [result]
    for row in rows:
        for item in [row, *row.get("matches", []), *row.get("course_convention_sources", [])]:
            url = item.get("url")
            if isinstance(url, str) and url.startswith(previous + "/"):
                item["url"] = origin + url[len(previous):]


def with_viewer(v, result):
    from .preview import save_preview
    if result == []:
        return []
    if os.environ.get("INKBOOK_PREVIEW") == "file":
        return save_preview(v, result)
    try:
        previous = f"http://127.0.0.1:{v.port}"
        origin = ensure_viewer(v)
        if origin != previous:
            _update_preview_links(result, previous, origin)
        return result
    except (RuntimeError, OSError) as exc:
        preview = save_preview(v, result)
        if isinstance(preview,list):
            return [{**row, "viewer_message":str(exc)} for row in preview]
        return {**preview, "viewer_message":str(exc)}
