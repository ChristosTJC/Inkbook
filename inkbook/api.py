"""Shared command boundary for the browser, MCP and the local Codex CLI."""
import base64
from pathlib import Path

from .circuits import rc_diagram
from .store import MAX_IMAGE, require


def notebook_scope(v, notebook=None, course=None):
    """Accept either public spelling of a scope. Never pick a winner between disagreeing scopes."""
    if notebook is None:
        return course
    if course is not None:
        require(v.notebook(notebook)["id"] == v.notebook(course)["id"], "科目与所选笔记本不一致")
    return notebook


def dispatch(v, name, args, *, local=False):
    if name in ("catalog","search") and "course" in args:
        args = dict(args)
        args["notebook"] = notebook_scope(v,args.get("notebook"),args.pop("course"))
    if name == "create" and "course" not in args and args.get("notebook") is not None:
        args = {**args,"course":v.notebook(args["notebook"])["course"]}
    actions = {"notebooks":v.notebooks,"notebook":v.notebook,"new_notebook":v.create_notebook,"move_note":v.move_note,
               "catalog":v.catalog,"search":v.search,"read":v.context,"create":v.create,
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
