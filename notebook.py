#!/usr/bin/env python3
import argparse
import json
import os
import sys
import webbrowser
from pathlib import Path
from urllib.error import HTTPError

from inkbook.api import dispatch
from inkbook.store import Vault, atomic
from inkbook.viewer import Server, ensure_viewer, with_viewer
from inkbook.exporter import export_bytes


def main():
    p=argparse.ArgumentParser(description="页间 · 在你常用的 AI 对话里记课程笔记")
    p.add_argument("--vault",help="笔记目录，默认使用项目下的 notebooks/")
    p.add_argument("--port",type=int,default=int(os.getenv("INKBOOK_PORT","8765")))
    commands=p.add_subparsers(dest="command",required=True)
    for name,desc in (("serve","运行本地网页"),("open","启动并打开笔记本"),("mcp","启动本地 stdio MCP")):
        commands.add_parser(name,help=desc)
    connect=commands.add_parser("connect",help="把笔记工具接入已有智能体，复用当前对话与模型")
    connect.add_argument("--client",choices=("deepseek-harness","chatgpt-work","codex","opencode","opencode-v1","generic"),
                         help="为本机 DeepSeek Harness、ChatGPT Work 或 Codex 注册；opencode 和 generic 输出可合并的配置")
    connect.add_argument("--project",type=Path,help="在指定课程文件夹安装项目指令，允许有本机工具的学习对话调用同一笔记库")
    connect.add_argument("--course",help="该项目的默认课程名，与 --project 同用")
    connect.add_argument("--with-mcp",action="store_true",help="绑定项目时也注册 MCP，省略 --client 时使用 Codex")
    connect.add_argument("--show",action="store_true",help="预览项目指令或所选客户端的 MCP 配置")
    chat=commands.add_parser("chat",help="可选的独立 DeepSeek API 终端")
    chat.add_argument("--model",help="独立终端使用的 DeepSeek 模型名")
    call=commands.add_parser("call",help="通过 UTF-8 JSON 调用笔记工具")
    call.add_argument("action",choices=("notebooks new_notebook notebook move_note catalog search read create insert edit arrange paper lettering "
                                       "diagram image arrow textbooks prepare_textbook import_textbook download_textbook lookup_textbook "
                                       "review_deck review_answer review_mark").split())
    call.add_argument("--file",type=Path,help="含参数的 UTF-8 JSON 文件，默认从标准输入读取")
    call.add_argument("--json",dest="inline",help="直接给出 JSON 参数")
    call.add_argument("--viewer",action="store_true",help="确保返回的预览入口已经启动")
    export=commands.add_parser("export",help="导出单科、单篇或全部课程 PDF，或导出单页 PNG")
    export.add_argument("output",type=Path)
    export.add_argument("--note",help="单篇笔记编号")
    export.add_argument("--notebook",help="课程笔记本编号或科目名")
    export.add_argument("--course",help="本科名称或简称，例如 大学物理 或 大物")
    export.add_argument("--page",type=int,default=1)
    a=p.parse_args()
    v=Vault(a.vault,a.port)
    if a.command=="connect":
        from inkbook.connect import connect_client, connect_project
        if a.project is not None:
            connect_project(v,a.project,course=a.course,show=a.show)
            if a.with_mcp or a.client:
                try:
                    connect_client(v,a.client or "codex",show=a.show)
                except (OSError, ValueError) as error:
                    raise ValueError(f"课程项目 {a.project.resolve()} 的 Inkbook 指令已就绪。用户级 MCP 注册失败：{error}") from error
        elif a.course is not None or a.with_mcp:
            p.error("connect --course 和 --with-mcp 需要同时指定 --project")
        else:
            connect_client(v,a.client or "codex",show=a.show)
    elif a.command=="serve":
        with Server(v) as server:
            print(f"页间  http://127.0.0.1:{v.port}/",flush=True)
            server.serve_forever()
    elif a.command=="open":
        url=ensure_viewer(v)+"/"
        webbrowser.open(url)
        print(url)
    elif a.command=="mcp":
        from inkbook.mcp_server import serve
        serve(v)
    elif a.command=="chat":
        from inkbook.deepseek import study_chat
        study_chat(v,a.model or os.getenv("DEEPSEEK_MODEL") or "deepseek-flash")
    elif a.command=="export":
        fmt=a.output.suffix.lower().lstrip(".")
        if fmt not in ("pdf","png"):
            p.error("导出文件名须以 .pdf 或 .png 结尾")
        scope={k:value for k,value in (("notebook",a.notebook),("course",a.course)) if value is not None}
        atomic(a.output,export_bytes(v,dict(note_id=a.note,page=a.page,format=fmt,**scope)))
        print(a.output.resolve())
    else:
        if a.file:
            args=json.loads(a.file.read_text(encoding="utf-8-sig"))
        elif a.inline:
            args=json.loads(a.inline)
        else:
            accepts_empty = a.action in ("catalog", "notebooks")
            raw = b"" if accepts_empty and sys.stdin.isatty() else sys.stdin.buffer.read()
            args = {} if accepts_empty and not raw.strip() else json.loads(raw.decode("utf-8-sig"))
        if not isinstance(args, dict):
            p.error("调用参数必须是 JSON 对象")
        result=dispatch(v,a.action,args,local=True)
        if a.viewer and (a.action=="search" or isinstance(result, dict) and "url" in result):
            result=with_viewer(v,result)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        main()
    except HTTPError as error:
        sys.exit(error.read().decode("utf-8",errors="replace"))
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as error:
        sys.exit(str(error))
