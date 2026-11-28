"""Shared command boundary for the browser, MCP and the local Codex CLI."""
import base64
from pathlib import Path

from .circuits import rc_diagram
from .store import MAX_IMAGE, require


def dispatch(v, name, args, *, local=False):
    actions = {"catalog":v.catalog,"search":v.search,"read":v.context,"create":v.create,
               "insert":v.insert,"edit":v.edit,"arrange":v.arrange,"paper":v.settings,"arrow":v.arrow}
    if name in actions:
        return actions[name](**args)
    if name == "diagram":
        if args.get("template") == "rc-lowpass":
            raw = rc_diagram()
        else:
            raw = args["svg"].encode("utf-8")
        return {"asset":v.asset(raw)}
    if name == "image":
        if local and args.get("path"):
            path = Path(args["path"]).expanduser()
            require(path.is_file() and path.stat().st_size <= MAX_IMAGE, "找不到图片，或图片超过 20 MiB")
            raw = path.read_bytes()
        else:
            raw = base64.b64decode(args["base64_data"],validate=True)
        return {"asset":v.asset(raw)}
    raise ValueError("未知操作 "+name)
