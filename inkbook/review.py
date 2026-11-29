"""Course self-tests read answers directly from the original note block."""
import hashlib
import json
import re

from .store import Conflict, atomic, require, write_lock
from .subjects import build_shelf, canonical, course_labels, notebook_id, resolve_book


def markdown_marker(words):
    # Plain 问：, Markdown **问**： and **问：** all introduce the same text.
    return re.compile(rf"^(?:\*\*{words}\s*[：:]\*\*|(?:\*\*)?{words}(?:\*\*)?\s*[：:])\s*", re.I)


QUESTION_PREFIX = markdown_marker(r"(?:Q(?:uestion)?|问(?:题)?|(?:我(?:当时)?的|当时的)?疑问|自测题?|卡住的地方)")
ANSWER_PREFIX = markdown_marker(r"(?:A(?:nswer)?|答(?:案)?|答复|回答)")
DIVIDER = re.compile(r"(?<!\\)[:：]|[—–]+|\s[-·]\s|[，,]\s*(?=因为|所以|原因是|答案是)")
ASKS = re.compile(r"为什么|为何|为啥|怎样|怎么|如何|什么|哪[里儿个些种一步条边]|能否|是否|能不能|多少|几何意义是什么|"
                  r"^(?:why|how|what|which|where|when|under what)\b", re.I)
VAGUE = re.compile(r"(?:(?:我|这|那|是|会|能|要|了|呢|吗|当时|之前|到底|想错|弄错|这个|那个|这样|那样|"
                   r"为什么|为何|为啥|怎么|怎么办|怎么样|回事|什么|原因|错因|问题|疑问))+|"
                   r"(?:why|how|what|why is that|how so)", re.I)


def old_prompt(line):
    """Split a legacy heading or Q/A line at the end of the actual question."""
    line = re.sub(r"^(?:>\s*|#{1,6}\s+)+", "", line.strip())
    prefix = QUESTION_PREFIX.match(line)
    if prefix:
        line = line[prefix.end():]
    bold = line.startswith("**") or bool(prefix and prefix[0].count("**") % 2)
    line = line.removeprefix("**").strip()
    end = re.search(r"[？?]", line[:281])
    question, inline = (line[:end.end()], line[end.end():]) if end else (line, "")
    # In "在这个条件下：为什么…", keep the condition. In "为什么…：因为…",
    # the first clause is already a question and the second belongs on the back.
    for divider in DIVIDER.finditer(question[:281]):
        if ASKS.search(question[:divider.start()]) or (prefix and not end):
            question, inline = line[:divider.start()], line[divider.end():]
            break
    question = question.removesuffix("**").strip()
    stem = question.rstrip("?？").strip()
    if (not stem or len(question) > 280 or re.search(r"[。！!]|(?:答案|答)\s*[:：]|[，,：:]\s*(?:因为|所以|原因是)", stem)
            or VAGUE.fullmatch(canonical(stem))):
        return "", ""
    if not (end or prefix) and (not ASKS.search(stem) or re.match(r"^(?:研究|说明|浅析|回顾|讲解|讨论|整理|本节|这就是)",stem)):
        return "", ""
    inline = inline.strip()
    if bold and inline.startswith("**"):
        inline = inline[2:].lstrip()
    return question, ANSWER_PREFIX.sub("",inline)


def prompt_and_answer(block):
    if block.get("review_excluded"):
        return "", ""
    field = "caption" if block["kind"] == "image" else "text"
    body = block.get(field, "").strip()
    first, _, rest = body.partition("\n")
    first_question, inline = old_prompt(first)
    label_question, label_answer = old_prompt(block.get("label", ""))
    question = block.get("review_question") or label_question or first_question
    if not question:
        return "", ""
    answer = body
    if first_question and first_question.rstrip("？?") == question.rstrip("？?"):
        answer = ANSWER_PREFIX.sub("", "\n".join(filter(None, (inline, rest))).strip()).strip()
    if label_answer and not answer.startswith(label_answer):
        answer = "\n\n".join(filter(None,(label_answer,answer)))
    if not answer and not block.get("asset"):
        return "", ""
    return question, answer


def revision_of(block, question, answer):
    # Paper, image width or the order of other blocks do not change the answer.
    content = [question, answer, block.get("label"), block.get("asset"), block.get("strokes") or []]
    raw = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()[:20]


def progress(v):
    try:
        return json.loads((v.root / "review-progress.json").read_bytes())
    except FileNotFoundError:
        return {}


def deck(v, notebook):
    notes = v.all()
    shelf = build_shelf(v._shelf_records(), notes, v.port)
    course = resolve_book(notebook, shelf, course_labels(shelf))
    marks = progress(v)
    cards = []
    for note in sorted(notes, key=lambda n: (n["chapter"], n["title"], n["id"])):
        if notebook_id(note["course"]) != course["id"]:
            continue
        for block in note["blocks"]:
            question, answer = prompt_and_answer(block)
            if not question:
                continue
            revision = revision_of(block, question, answer)
            saved = marks.get(note["id"], {}).get(block["id"], {})
            state = saved["state"] if saved.get("revision") == revision else "new"
            cards.append({"note_id":note["id"], "block_id":block["id"], "chapter":note["chapter"],
                          "title":note["title"], "question":question, "state":state, "revision":revision,
                          "url":v.link(note, block["id"])})
    order = {"again":0, "new":1, "known":2}
    cards.sort(key=lambda card: order[card["state"]])
    return {"course":course["course"], "cards":cards}


def answer(v, notebook, note_id, block_id):
    course = v.notebook(notebook)
    note = v.read(note_id)
    require(notebook_id(note["course"]) == course["id"], "这道题已不在选定的课程本中")
    block = next((b for b in note["blocks"] if b["id"] == block_id), None)
    require(block is not None, "这段笔记已移除，请刷新自测题目")
    question, body = prompt_and_answer(block)
    require(question, "这段笔记当前未加入自测，请刷新题目")
    label = block.get("label", "")
    answer_label = "" if old_prompt(label)[0] else label
    return {"note_id":note_id, "block_id":block_id, "question":question, "block":block,
            "answer_text":body, "answer_label":answer_label,
            "revision":revision_of(block, question, body), "url":v.link(note, block_id)}


def mark(v, notebook, note_id, block_id, revision, state):
    require(state in ("again", "known"), "请选择还想再练或已掌握")
    with write_lock(v.root):
        current = answer(v, notebook, note_id, block_id)
        if revision != current["revision"]:
            raise Conflict("原题或解释已更新，请重新查看后标记")
        marks = progress(v)
        note_marks = marks.setdefault(note_id, {})
        value = {"revision":revision, "state":state}
        if note_marks.get(block_id) != value:
            note_marks[block_id] = value
            atomic(v.root / "review-progress.json", (json.dumps(marks, indent=2)+"\n").encode())
    return {"note_id":note_id, "block_id":block_id, **value}
