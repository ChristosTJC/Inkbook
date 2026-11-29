"""Connect a learning project or an agent's MCP settings to one vault."""
import codecs
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from .store import ROOT, write_lock


PROJECT_START = "<!-- inkbook:study-notes:start -->"
PROJECT_END = "<!-- inkbook:study-notes:end -->"


def project_guidance(vault, course=None):
    if course is not None and (not course.strip() or len(course) > 180 or
                                any(ord(c) < 32 for c in course)):
        raise ValueError("请提供单行的课程名称，最多 180 字")
    course_hint = ("本项目默认课程为 " + json.dumps(course.strip(), ensure_ascii=False) + "，学生点名其他课程时按当次要求。"
                   if course else "从当前讨论确定课程，优先使用学生点名的课程。")
    args = [sys.executable, "-X", "utf8", str(ROOT / "notebook.py"),
            "--vault", str(vault.root), "--port", str(vault.port), "call"]
    return "\n".join([
        PROJECT_START, "## 学习笔记用 Inkbook", "",
        "在学习对话中理解整句意图。「做个笔记」「这题记下，帮助以后复习」「记一下刚才卡住的地方」「把图贴进去」均要求写入 Inkbook。"
        "学生只在提问、问用法、引用例句或明确说「先别记」时继续讨论。明确要求单独的 Markdown 文件时按指定格式交付。"
        + course_hint, "",
        f"读取这台电脑上的工作说明 {ROOT / 'AGENTS.md'}。已连接到这份笔记库的 Inkbook MCP 可直接使用。"
        "其他有本机命令权限的学习对话使用下列 Python 入口；可在当前项目目录执行，参数和中文原文通过 UTF-8 JSON 传递。", "",
        "~~~python", "import json, subprocess", "",
        "def inkbook(action, params, *, viewer=False):",
        f"    command = {args!r} + [action]",
        "    if viewer:", "        command.append('--viewer')",
        "    output = subprocess.check_output(command, input=json.dumps(params, ensure_ascii=False).encode('utf-8'))",
        "    return json.loads(output)", "~~~", "",
        "先用 notebooks 确认课程，首次为新课或新年级记录时用 prepare_textbook；search 检索后用 read 阅读候选原段。"
        "在对应块旁 insert，缺少合适小节时 create；题图和截图先用 image 导入原图。"
        "以上均为 CLI 操作名，MCP 使用同义工具。稳定 key 用于重复记录时去重。", "",
        "写入时请求预览链接，再用返回的 note_id 和 read 回读，核对该段内容与附件。本机命令可用时用上方入口回读，以确认写入的就是本项目绑定的笔记库。"
        "回复给出课程 → 章节 → 小节及可打开的 url。重复时给出现有段落。若无工具权限或写入失败，说明具体障碍和未入库状态。", PROJECT_END,
    ])


def merged_guidance(original, block):
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    try:
        source = original[len(bom):].decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError("原有项目指令采用其他字符编码，请先另存为 UTF-8。原文件已保留。") from error
    if "\x00" in source:
        raise ValueError("原有项目指令含空字符，请先另存为 UTF-8。原文件已保留。")
    line_end = re.search(r"\r\n|\n|\r", source)
    newline = line_end.group() if line_end else "\n"
    block = block.replace("\n", newline)
    starts, ends = [], []
    offset = 0
    for line in source.splitlines(keepends=True):
        marker = line.strip().casefold()
        if marker == PROJECT_START:
            starts.append(offset)
        elif marker == PROJECT_END:
            ends.append(offset + len(line.rstrip("\r\n")))
        offset += len(line)
    if not starts and not ends:
        gap = "" if not source else newline if source.endswith(("\n", "\r")) else newline * 2
        updated = source + gap + block + newline
    elif len(starts) == len(ends) == 1 and starts[0] < ends[0]:
        updated = source[:starts[0]] + block + source[ends[0]:]
    else:
        raise ValueError("已有 Inkbook 指令标记不完整或有多组，请核对项目指令。原文件已保留。")
    return bom + updated.encode("utf-8")


def update_settings_file(path, merge):
    """Keep unrelated bytes, file mode and concurrent Inkbook registrations intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(os.path.normcase(str(path.parent.resolve())).encode()).hexdigest()[:20]
    with write_lock(Path(tempfile.gettempdir()) / ("inkbook-link-" + key)):
        if path.is_symlink():
            raise ValueError(f"{path} 是符号链接，可用 --show 预览后手动合并。")
        exists = path.exists()
        original = path.read_bytes() if exists else b""
        updated = merge(original)
        if updated != original:
            temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".inkbook-link-", delete=False)
            tmp = Path(temp.name)
            try:
                with temp:
                    temp.write(updated)
                    temp.flush()
                    os.fsync(temp.fileno())
                if exists:
                    tmp.chmod(stat.S_IMODE(path.stat().st_mode))
                if path.exists() != exists or (exists and path.read_bytes() != original):
                    raise ValueError(f"{path} 刚被其他程序修改，请重新运行接入命令")
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        if path.read_bytes() != updated:
            raise ValueError(f"{path} 在核对时已变化，请重新读取并检查")
    return "already_connected" if updated == original else "connected"


def connect_project(vault, project, *, course=None, show=False):
    project = Path(project).expanduser().resolve()
    if not project.is_dir():
        raise ValueError("请选择已经存在的课程项目文件夹")
    override = project / "AGENTS.override.md"
    path = override if override.is_file() and override.read_bytes().strip() else project / "AGENTS.md"
    block = project_guidance(vault, course)
    if show:
        print(block)
        return
    status = update_settings_file(path, lambda original: merged_guidance(original, block))
    result = {"status":status, "instructions":str(path), "vault":str(vault.root), "course":course,
              "message":"项目指令已核对。请在该文件夹的学习对话中说「列出我的 Inkbook 课程」检查连接。"}
    print(json.dumps(result, ensure_ascii=False, indent=2))


def codex_cli():
    if installed := shutil.which("codex"):
        return installed
    binary = "codex.exe" if os.name == "nt" else "codex"
    extensions = Path.home() / ".vscode/extensions"
    choices = sorted(extensions.glob(f"openai.chatgpt-*/bin/*/{binary}"),
                     key=lambda p:p.stat().st_mtime, reverse=True)
    return str(choices[0]) if choices else None


def stdio_server(vault):
    return {"command": sys.executable,
            "args": ["-X", "utf8", str(ROOT / "notebook.py"), "--vault", str(vault.root),
                     "--port", str(vault.port), "mcp"]}


def connect_codex(vault, *, show=False):
    server = stdio_server(vault)
    command, args = server["command"], server["args"]
    config = "[mcp_servers.inkbook]\ncommand = " + json.dumps(command, ensure_ascii=False)
    config += "\nargs = " + json.dumps(args, ensure_ascii=False)
    if show:
        print(config)
        return
    cli = codex_cli()
    if not cli:
        # Desktop Work can use a local Codex host without the CLI on PATH.
        from .host_config import merge_codex
        path = Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").expanduser() / "config.toml"
        status = update_settings_file(path.resolve(), lambda raw: merge_codex(raw, server, config))
        print(f"{status} · {path}\n重新启动该主机上的 ChatGPT Work 或 Codex，在新对话里说「列出我的学习笔记」。")
        return
    current = subprocess.run([cli,"mcp","get","inkbook","--json"],capture_output=True,
                             text=True,encoding="utf-8",errors="replace")
    if current.returncode == 0:
        registered = json.loads(current.stdout)
        transport = registered.get("transport",{})
        previous = transport.get("args",[])
        old_defaults = ["-X","utf8",str(ROOT / "notebook.py"),"mcp"]
        same_old = (previous == old_defaults and vault.root == ROOT/"notebooks" and vault.port == 8765
                    and not transport.get("env",{}))
        if (registered.get("enabled",True) and transport.get("command")==command
                and (previous == args or same_old)):
            print("inkbook 已注册到这一份笔记。在同一主机的 Codex 或本机 ChatGPT Work 新开对话，使用 /mcp 查看。")
            return
        raise ValueError("已有名为 inkbook 的其他配置。请用 codex mcp get inkbook 核对，或为第二份笔记选择其他名称。")
    if "no mcp server named" not in current.stderr.lower() and "not found" not in current.stderr.lower():
        raise ValueError("读取 Codex 用户配置失败。\n"+current.stderr.strip())
    saved = subprocess.run([cli,"mcp","add","inkbook","--",command,*args],capture_output=True,
                           text=True,encoding="utf-8",errors="replace")
    if saved.returncode != 0:
        raise ValueError("Codex 未能保存用户配置。\n"+saved.stderr.strip()+"\n可手动添加\n"+config)
    print("已注册 inkbook。在同一主机的 Codex 或本机 ChatGPT Work 重开对话，用 /mcp 查看，再说「列出我的学习笔记」。")


def connect_client(vault, client, *, show=False):
    if client in ("codex", "chatgpt-work"):
        return connect_codex(vault, show=show)
    server = stdio_server(vault)
    if client == "deepseek-harness":
        from .host_config import deepseek_patch, merge_deepseek
        patch = deepseek_patch(server)
        if show:
            print(patch, end="")
            return
        path = Path(os.environ.get("DSH_HOME") or Path.home()/".dsh").expanduser() / "cordis.patch.yml"
        status = update_settings_file(path.resolve(), lambda raw: merge_deepseek(raw, patch))
        print(f"{status} · {path}\n重新加载或重启原来的 DeepSeek Harness，再说「列出我的学习笔记」。")
        return
    if client in ("opencode", "opencode-v1"):
        entry = {"type": "local", "command": [server["command"], *server["args"]]}
        if client == "opencode-v1":
            settings = {"mcp": {"inkbook": entry}}
        else:
            settings = {"mcp": {"servers": {"inkbook": {**entry, "protocol": "legacy"}}}}
    elif client == "generic":
        settings = {"mcpServers": {"inkbook": server}}
    else:
        raise ValueError(f"未知客户端 {client}")
    # Machine-readable snippets for clients with their own config editors.
    print(json.dumps(settings, ensure_ascii=False, indent=2))
