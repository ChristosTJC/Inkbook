import hashlib
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler

from .api import dispatch
from .exporter import export_bytes
from .lettering import stylesheet
from .store import ROOT, Conflict, require

WEB = ROOT/"web"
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
                return self.reply(200,{"name":"inkbook","vault":vault_id(self.server.v)})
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


def ensure_viewer(v):
    origin=f"http://127.0.0.1:{v.port}"
    def available():
        try:
            with local_http.open(origin+"/api/status",timeout=.7) as reply:
                info=json.load(reply)
            if info.get("name")!="inkbook" or info.get("vault")!=vault_id(v):
                raise RuntimeError(f"端口 {v.port} 正在服务其他笔记目录。请另设 INKBOOK_PORT。")
            return True
        except URLError as exc:
            if isinstance(exc.reason, PermissionError):
                raise RuntimeError("客户端限制访问本机端口") from exc
            return False
        except TimeoutError:
            return False
    if not available():
        args=[sys.executable,"-X","utf8",str(ROOT/"notebook.py"),"--vault",str(v.root),"--port",str(v.port),"serve"]
        flags = {"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
        subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
        for _ in range(50):
            time.sleep(.1)
            if available():
                break
        else:
            raise RuntimeError(f"预览服务未能启动。运行 python notebook.py --port {v.port} serve 查看原因。")
    return origin


def with_viewer(v, result):
    from .preview import save_preview
    if result == []:
        return []
    if os.environ.get("INKBOOK_PREVIEW") == "file":
        return save_preview(v, result)
    try:
        ensure_viewer(v)
        return result
    except (RuntimeError, OSError) as exc:
        preview = save_preview(v, result)
        if isinstance(preview,list):
            return [{**row, "viewer_message":str(exc)} for row in preview]
        return {**preview, "viewer_message":str(exc)}
