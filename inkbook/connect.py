"""Register an absolute entry point and vault in the user's Codex MCP configuration."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .store import ROOT


def codex_cli():
    if installed := shutil.which("codex"):
        return installed
    binary = "codex.exe" if os.name == "nt" else "codex"
    extensions = Path.home() / ".vscode/extensions"
    choices = sorted(extensions.glob(f"openai.chatgpt-*/bin/*/{binary}"),
                     key=lambda p:p.stat().st_mtime, reverse=True)
    return str(choices[0]) if choices else None


def connect_codex(vault, *, show=False):
    entry = str(ROOT / "notebook.py")
    command = sys.executable
    args = ["-X","utf8",entry,"--vault",str(vault.root),"--port",str(vault.port),"mcp"]
    config = "[mcp_servers.inkbook]\ncommand = " + json.dumps(command, ensure_ascii=False)
    config += "\nargs = " + json.dumps(args, ensure_ascii=False)
    if show:
        print(config)
        return
    cli = codex_cli()
    if not cli:
        raise ValueError("没有找到本机 Codex 命令。可在用户配置 ~/.codex/config.toml 中添加\n"+config)
    current = subprocess.run([cli,"mcp","get","inkbook","--json"],capture_output=True,
                             text=True,encoding="utf-8",errors="replace")
    if current.returncode == 0:
        server = json.loads(current.stdout)
        transport = server.get("transport",{})
        previous = transport.get("args",[])
        old_defaults = ["-X","utf8",entry,"mcp"]
        same_old = (previous == old_defaults and vault.root == ROOT/"notebooks" and vault.port == 8765
                    and not transport.get("env",{}))
        if (server.get("enabled",True) and transport.get("command")==command
                and (previous == args or same_old)):
            print("inkbook 已注册到这一份笔记。新开 Codex 对话，使用 /mcp 查看。")
            return
        raise ValueError("已有名为 inkbook 的其他配置。请用 codex mcp get inkbook 核对，或为第二份笔记选择其他名称。")
    if "no mcp server named" not in current.stderr.lower() and "not found" not in current.stderr.lower():
        raise ValueError("读取 Codex 用户配置失败。\n"+current.stderr.strip())
    saved = subprocess.run([cli,"mcp","add","inkbook","--",command,*args],capture_output=True,
                           text=True,encoding="utf-8",errors="replace")
    if saved.returncode != 0:
        raise ValueError("Codex 未能保存用户配置。\n"+saved.stderr.strip()+"\n可手动添加\n"+config)
    print("已注册 inkbook。请在其他本机 Codex 项目新开对话，用 /mcp 查看，然后说「列出我的学习笔记」。")
