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
    if name == "lettering":
        from .lettering import update
        return update(v, local=local, **args)
    if name in ("review_deck", "review_answer", "review_mark"):
        from . import review
        action = {"review_deck":review.deck, "review_answer":review.answer, "review_mark":review.mark}[name]
        return action(v, **args)
    if name in ("textbooks","prepare_textbook","import_textbook","download_textbook","lookup_textbook"):
        from . import textbooks
        if name == "textbooks":
            return textbooks.list_books(v,**args)
        if name == "lookup_textbook":
            result = textbooks.lookup(v,**args)
            return textbooks.local_page_links(v,result) if local and args.get('page') is not None else result
        require(local,"请从本地学习对话或命令行接入教材")
        if name == "prepare_textbook":
            return textbooks.prepare(v,**args)
        if name == "import_textbook":
            return textbooks.install(v,**args)
        require("registered" not in args,"请提供出版社、作者或开放馆藏的来源页")
        return textbooks.download_book(v,**args)
    if name in ("catalog","search") and "course" in args:
        args = dict(args)
        args["notebook"] = notebook_scope(v,args.get("notebook"),args.pop("course"))
    if name == "create" and "course" not in args and args.get("notebook") is not None:
        args = {**args,"course":v.notebook(args["notebook"])["course"]}
    if local and name in ('create','insert'):
        from .textbook_tools import TextbookSession
        course = (args.get('notebook') or args.get('course')) if name=='create' else v.read(args['note_id'])['course']
        args = dict(args)
        grade = args.pop('grade',None)
        session = TextbookSession(v)
        ready = session.prepare(course,grade)
        if any('textbook_ref' in b for b in args.get('blocks',[])):
            args['blocks'] = session.cited_blocks(course,grade,args['blocks'])
        action = v.create if name=='create' else v.insert
        return {**action(**args),'textbook_status':ready['status']}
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
