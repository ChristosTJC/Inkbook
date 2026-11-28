"""Course notebooks derived from editable note metadata and a small shelf registry."""
import hashlib
import re
import unicodedata
from collections import Counter, defaultdict


# Full course titles remain distinct even when students use the same abbreviation.
COMMON_ABBREVIATIONS = {
    "模电": ("模拟电路", "模拟电子技术", "模拟电子技术基础"),
    "数电": ("数字电路", "数字电子技术", "数字电子技术基础"),
    "大物": ("大学物理", "大学物理学"),
    "概率": ("概率论", "概率论与数理统计", "概率与数理统计"),
    "复变": ("复变函数", "复变函数与积分变换", "复变函数论"),
    "高数": ("高等数学",),
    "线代": ("线性代数",),
}
SEMESTER_SUFFIX = re.compile(r"(?:[-—·]\s*)?(?:\(([上下])册?\)|([上下])册?)")


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def notebook_id(course):
    return "book-" + hashlib.sha256(canonical(course).encode()).hexdigest()[:20]


def unique_labels(labels):
    known = set()
    result = []
    for label in labels:
        key = canonical(label)
        if key not in known:
            known.add(key)
            result.append(label.strip())
    return result


def common_aliases(course):
    title = canonical(course)
    for short, full_names in COMMON_ABBREVIATIONS.items():
        for full in full_names:
            if title == full:
                return [short]
            if title.startswith(full):
                match = SEMESTER_SUFFIX.fullmatch(title[len(full):].strip())
                if match:
                    term = match.group(1) or match.group(2)
                    return [short, short + term, short + term + "册",
                            f"{short}（{term}）", f"{short}（{term}册）"]
    return []


def build_shelf(records, notes, port):
    books = {}
    chapters = defaultdict(Counter)

    def add_course(course, aliases=()):
        book_id = notebook_id(course)
        if book_id not in books:
            books[book_id] = {
                "id": book_id, "course": course, "aliases": unique_labels([*aliases, *common_aliases(course)]),
                "count": 0, "chapters": [], "url": f"http://127.0.0.1:{port}/?book={book_id}",
            }
        return books[book_id]

    for record in records:
        add_course(record["course"], record.get("aliases", []))
    for note in notes:
        book = add_course(note["course"])
        book["count"] += 1
        chapters[book["id"]][note["chapter"]] += 1
    for book in books.values():
        book["chapters"] = [{"name": name, "count": count}
                            for name, count in sorted(chapters[book["id"]].items())]
    return books


def course_labels(books):
    labels = defaultdict(set)
    for book in books.values():
        for alias in book["aliases"]:
            labels[canonical(alias)].add(book["id"])
    # An exact title identifies its own notebook even when another course has a related alias.
    for book in books.values():
        labels[canonical(book["course"])] = {book["id"]}
    return labels


def resolve_book(value, books, labels, required=True):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请选择有效的课程本名称或编号")
    key = canonical(value)
    if key in books:
        return books[key]
    ids = labels.get(key, set())
    if len(ids) > 1:
        names = "、".join(sorted(books[i]["course"] for i in ids))
        raise ValueError(f"课程简称「{value}」对应多本笔记，请指定课程全名或编号（{names}）")
    if ids:
        return books[next(iter(ids))]
    if required:
        raise ValueError(f"找不到课程本「{value}」")
    return None


def mentioned_books(query, labels):
    """One course label narrows search, including both terms of an ambiguous abbreviation."""
    text = canonical(query)
    hits = []
    for label, ids in labels.items():
        left = r"(?<![a-z0-9])" if label[0].isascii() and label[0].isalnum() else ""
        right = r"(?![a-z0-9])" if label[-1].isascii() and label[-1].isalnum() else ""
        for hit in re.finditer(left + re.escape(label) + right, text):
            # “概率” is also a normal word in physics, electronics and many other subjects.
            if label == "概率" and not probability_course_reference(text, hit.start(), hit.end()):
                continue
            hits.append((hit.start(), hit.end(), ids))
    groups = set()
    furthest = -1
    for start, end, matches in sorted(hits, key=lambda h: (h[0], -h[1])):
        if end > furthest:
            groups.add(frozenset(matches))
            furthest = end
    return groups.pop() if len(groups) == 1 else None


def probability_course_reference(text, start, end):
    before, after = text[:start].rstrip(), text[end:].lstrip()
    if after.startswith(("课", "笔记本", "笔记里", "这门", "这个科目", "这本")):
        return True
    lead = ("在", "查", "到", "看", "复习", "科目", "课程", "和", "与", "、", "《", "【", ":")
    tail = ("的", "中", "里", "和", "与", "、", "》", "】", ":")
    return (not before or before.endswith(lead)) and (not after or after.startswith(tail))
