"""Editable notes and content-addressed original images. Every commit edits one note."""
import base64
import hashlib
import json
import math
import os
import re
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree as ET

from .subjects import build_shelf, canonical, course_labels, mentioned_books, notebook_id, resolve_book, unique_labels

ROOT = Path(__file__).resolve().parents[1]
ASSET = re.compile(r"[0-9a-f]{64}\.(?:png|jpg|webp|svg|gif)")
ID = re.compile(r"[a-zA-Z0-9_-]{1,96}")
MAX_IMAGE = 20 * 1024 * 1024


class Conflict(ValueError):
    pass


def uid(prefix):
    return prefix + "-" + uuid.uuid4().hex[:14]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def string(value, name, limit=100000):
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit, f"请检查{name}（最多 {limit} 字符）")
    return value


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".saving-", delete=False) as tmp:
        name = tmp.name
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            Path(name).unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


@contextmanager
def write_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".write-lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            lock.seek(0)
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def clean_svg(data):
    require(len(data) <= 2_000_000 and b"<!" not in data, "请使用静态 SVG")
    try:
        node = ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError("SVG 格式无效") from exc
    tags = set("svg g path line rect circle ellipse polyline polygon text tspan title desc defs marker clipPath".split())
    attrs = set("""xmlns viewBox width height x y x1 y1 x2 y2 cx cy r rx ry d points
        fill stroke color opacity fill-opacity stroke-opacity stroke-width stroke-linecap
        stroke-linejoin stroke-dasharray fill-rule clip-rule font-size font-family font-weight
        font-style text-anchor dominant-baseline alignment-baseline baseline-shift transform
        dx dy id marker-end marker-start markerWidth markerHeight refX refY orient markerUnits
        preserveAspectRatio vector-effect clip-path""".split())
    for e in node.iter():
        e.tag = e.tag.removeprefix("{http://www.w3.org/2000/svg}")
        require(e.tag in tags, f"SVG 元素不支持 {e.tag}")
        for k, v in e.attrib.items():
            require(k in attrs and not re.search(r"(?:https?:|data:|javascript:|//|\\)", v, re.I), f"SVG 属性不支持 {k}")
            if "url(" in v.lower():
                require(re.fullmatch(r"url\(#[\w.-]+\)", v) is not None, "SVG 只接受图内引用")
    require(node.tag == "svg", "缺少 svg 根元素")
    box = [float(x) for x in re.split(r"[\s,]+", node.get("viewBox", "").strip()) if x]
    require(len(box) == 4 and all(map(math.isfinite, box)) and box[2] > 0 and box[3] > 0, "SVG 需要有效的 viewBox")
    node.set("xmlns", "http://www.w3.org/2000/svg")
    return ET.tostring(node, encoding="utf-8")


def asset_type(raw):
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return "svg"


def layout(fields):
    width, align = fields.get("width", 88), fields.get("align", "center")
    require(isinstance(width, (float, int)) and 15 <= width <= 100, "图片宽度应在 15% 到 100% 之间")
    require(align in ("left", "center", "right"), "请选择左、中、右对齐")
    strokes = fields.get("strokes", [])
    require(isinstance(strokes, list) and len(strokes) <= 2000, "批注格式无效")
    for s in strokes:
        require(isinstance(s, dict) and s.get("tool") in ("pen", "arrow"), "批注工具无效")
        require(re.fullmatch(r"#[0-9a-fA-F]{6}", s.get("color", "")) is not None, "批注颜色无效")
        pts = s.get("points")
        require(isinstance(pts, list) and 1 <= len(pts) <= 5000, "批注点数无效")
        require(all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in p) for p in pts), "批注坐标超出原图")
        require(isinstance(s.get("weight", 0.004), (int, float)) and .0005 <= s.get("weight", .004) <= .04, "批注线宽无效")
    return dict(width=width, align=align, strokes=strokes)


SYNONYMS = (
    ("一阶rc低通", "低通", "低频通过", "高频衰减", "高频信号会衰减", "输出取在电容", "电容两端", "low pass", "lowpass", "lpf"),
    ("一阶rc高通", "高通", "高频通过", "低频衰减", "输出取在电阻", "电阻两端", "high pass", "highpass", "hpf"),
    ("截止频率", "半功率点", "转折频率", "cutoff", "拐点频率"),
    ("互感", "线圈耦合", "相互感应", "mutual inductance", "磁链"),
    ("联合密度", "联合概率密度", "二维密度", "joint density"),
    ("积分区域", "积分域", "积分范围", "取值范围"),
    ("留数", "residue", "洛朗展开的负一次项"),
    ("有限长直导线", "直电流", "有限导线", "毕奥萨伐尔", "毕奥萨法"),
    ("高频", "频率越高", "频率升高", "提高频率", "增大频率", "频率变高"),
)

# A learner may remember a waveform getting shorter without recalling “衰减”.
SMALLER_OUTPUT = re.compile(r"(?:输出(?:电压)?|幅值|幅度|波形|读数|电压)"
                            r"(?:反而|反倒|随之|逐渐|越来越|会|却|变得|更|变)*"
                            r"(?:减小|变小|下降|降低|衰减|低|小|矮)")


def terms(text):
    s = canonical(text)
    out = set(re.findall(r"[a-z0-9]+", s))
    for word in re.findall(r"[\u3400-\u9fff]+", s):
        if len(word) == 1:
            out.add(word)
        out.update(word[i:i+n] for n in (2, 3) for i in range(len(word)-n+1))
    return out


def concepts(text):
    text = canonical(text)
    ids = {i for i, variants in enumerate(SYNONYMS) if any(v in text for v in variants)}
    if SMALLER_OUTPUT.search(text):
        ids.add(len(SYNONYMS))
    return ids


def readable_text(block):
    fields = (block.get(k) for k in ("label", "review_question", "text", "caption"))
    text = " ".join(value for value in fields if value)
    # Keep the citation's book and page; machine addresses are not study material.
    text = re.sub(r"\[([^\]\n]+)\]\((?:https?://|file:/|/textbooks/)[^\s)]+\)", r"\1", text)
    return " ".join(text.split())


def matched_excerpt(text, phrases, words, limit=210):
    if len(text) <= limit:
        return text
    folded = text.casefold()
    for phrase in sorted(phrases,key=len,reverse=True):
        at = folded.find(phrase)
        if at >= 0:
            start = min(len(text)-limit+2, max(0,at-35))
            break
    else:
        # Overlapping windows preserve phrases at boundaries. Prefer a window with
        # several matched terms over the first occurrence of a common syllable.
        width = limit-2
        markers = sorted(words, key=lambda term:(-len(term),term))[:64]
        starts = range(0,len(text)-width+1,width//2)
        start = max((*starts,len(text)-width),
                    key=lambda pos: sum(len(term) for term in markers if term in folded[pos:pos+width]))
    end = start+limit-2
    return ("…" if start else "") + text[start:end] + ("…" if end<len(text) else "")


def scoped_phrases(phrases, book):
    names = sorted({canonical(n) for n in (book["course"],*book["aliases"])},key=len,reverse=True)
    if phrases[0] in names:
        return phrases,True
    # Remove a course prefix only when followed by a separator or a course
    # expression. In “概率课里讲的概率密度” the second “概率” is part of the concept.
    prefix = re.compile(r"^(?:在|从|复习|查看|帮我找)?(?:"+"|".join(map(re.escape,names))+
                        r")(?:[\s:：，,]+|(?:课程|笔记本|笔记|课)?(?:里面|里|中|上)(?:讲过的|讲的|的)?|(?:课程|课)的|的)")
    return [prefix.sub("",p,count=1).strip() or p for p in phrases if p not in names],False


class Vault:
    def __init__(self, path=None, port=8765):
        self.root = Path(path or os.environ.get("INKBOOK_VAULT") or ROOT / "notebooks").resolve()
        self.notes = self.root / "notes"
        self.assets = self.root / "assets"
        self.shelf_file = self.root / "subjects.json"
        self.port = int(port)

    def path(self, note_id):
        require(isinstance(note_id, str) and ID.fullmatch(note_id), "笔记编号无效")
        return self.notes / (note_id + ".json")

    def all(self):
        return [json.loads(p.read_bytes()) for p in sorted(self.notes.glob("*.json"))]

    def _shelf_records(self):
        try:
            return json.loads(self.shelf_file.read_bytes())["notebooks"]
        except FileNotFoundError:
            return []

    def notebooks(self):
        books = build_shelf(self._shelf_records(), self.all(), self.port)
        return sorted(books.values(), key=lambda b: canonical(b["course"]))

    def notebook(self, ref):
        books = build_shelf(self._shelf_records(), self.all(), self.port)
        return resolve_book(ref, books, course_labels(books))

    def create_notebook(self, course, aliases=None):
        course = string(course, "课程名", 180).strip()
        aliases = [] if aliases is None else aliases
        require(isinstance(aliases, list) and len(aliases) <= 100, "请提供至多 100 个课程简称")
        aliases = unique_labels(string(a, "课程简称", 180).strip() for a in aliases)
        with write_lock(self.root):
            records = self._shelf_records()
            notes = self.all()
            books = build_shelf(records, notes, self.port)
            labels = course_labels(books)
            book = resolve_book(course, books, labels, required=False)
            status = "already_exists" if book else "created"
            name = book["course"] if book else course
            book_id = notebook_id(name)
            record = next((r for r in records if notebook_id(r["course"]) == book_id), None)
            saved = record.get("aliases", []) if record else []
            additions = []
            for alias in aliases:
                key = canonical(alias)
                claimed = labels.get(key, set())
                if key in books:
                    claimed = claimed | {key}
                require(not (claimed - {book_id}), f"简称「{alias}」已指向其他课程，请选择其他简称")
                if key != canonical(name):
                    additions.append(alias)
            merged = unique_labels([*saved, *additions])
            if record is None or merged != saved:
                if record is None:
                    records.append({"course": name, "aliases": merged})
                else:
                    record["aliases"] = merged
                data = {"format": 1, "notebooks": records}
                atomic(self.shelf_file, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())
            book = build_shelf(records, notes, self.port)[book_id]
            return {**book, "status": status}

    def read(self, note_id):
        path = self.path(note_id)
        if not path.is_file():
            raise ValueError("找不到这篇笔记")
        raw = path.read_bytes()
        n = json.loads(raw)
        n["version"] = hashlib.sha256(raw).hexdigest()[:20]
        return n

    def link(self, n, block=None):
        return f"http://127.0.0.1:{self.port}/?note={n['id']}" + ("#"+block if block else "")

    def info(self, n):
        return {**{k:n[k] for k in ("id", "course", "chapter", "title", "paper", "updated")},
                "notebook_id":notebook_id(n["course"])}

    def catalog(self, notebook=None):
        notes = self.all()
        if notebook is not None:
            books = build_shelf(self._shelf_records(), notes, self.port)
            selected = resolve_book(notebook, books, course_labels(books))
            notes = [n for n in notes if notebook_id(n["course"]) == selected["id"]]
        return [self.info(n) for n in sorted(notes, key=lambda x:(x["course"], x["chapter"], x["title"]))]

    def context(self, note_id):
        n = self.read(note_id)
        book_id = notebook_id(n["course"])
        convention = []
        sources = []
        for other in self.all():
            current = other["id"] == note_id
            if current:
                other = n
            lines = other.get("conventions", [])
            if not lines or notebook_id(other["course"]) != book_id:
                continue
            for line in lines:
                if line not in convention:
                    convention.append(line)
            sources.append({"note_id": other["id"], "chapter": other["chapter"],
                            "title": other["title"], "url": self.link(other),
                            "is_current": current, "conventions": lines})
        sources.sort(key=lambda source: (not source["is_current"], source["chapter"], source["title"], source["note_id"]))
        return {"arrows":[], "handwriting":"handwritten", **n,
                "notebook_id":book_id, "course_conventions":convention,
                "course_convention_sources": sources, "url":self.link(n)}

    def search(self, query, related=None, limit=8, notebook=None):
        phrases = [string(query,"搜索内容",2000)] + list(related or [])
        require(len(phrases) <= 13 and all(isinstance(p,str) and len(p)<=2000 for p in phrases), "相关检索词无效")
        phrases = [canonical(p) for p in phrases if p.strip()]
        notes = self.all()
        books = build_shelf(self._shelf_records(), notes, self.port)
        labels = course_labels(books)
        browse_course = notebook is None
        if browse_course:
            scope = mentioned_books(query,labels)
        else:
            book = resolve_book(notebook,books,labels)
            scope = {book["id"]}
            phrases,browse_course = scoped_phrases(phrases,book)
        words = set.union(*(terms(p) for p in phrases))
        ideas = set.union(*(concepts(p) for p in phrases))
        def score(s):
            t = terms(s)
            shared = len(words & t)
            clean = canonical(s)
            exact = any(p in clean for p in phrases)
            # After a paragraph-sized passage, additional detail should not
            # keep pushing a matching derivation below a short unrelated label.
            return 3.0*shared/(1+math.sqrt(min(len(t),120))) + 6*len(ideas & concepts(s)) + 5*exact
        found = []
        for n in notes:
            book_id = notebook_id(n["course"])
            if scope is not None and book_id not in scope:
                continue
            ranks = []
            for block in n["blocks"]:
                visible = readable_text(block)
                strength = max(score(visible), score(block.get("review_question","")),
                               .7*score(block.get("label","")), .3*score(block.get("key","")))
                if strength:
                    ranks.append((strength,block["id"],visible or "插图"))
            ranks.sort(key=lambda item:-item[0])
            hit = ranks[0][0] if ranks else 0
            course_names = [n["course"], *books[book_id]["aliases"]]
            course_terms = n["chapter"]
            # Once a course is selected, its name alone cannot establish a
            # content match. A query consisting of the course name still browses it.
            if browse_course:
                course_terms = " ".join([*course_names,course_terms])
            total = 2.8*score(n["title"]) + 1.7*score(" ".join(n.get("aliases",[]))) + score(course_terms) + 1.2*hit
            if total:
                found.append((total,n,ranks[:3]))
        results = []
        for total,n,ranks in sorted(found, key=lambda item:(-item[0],item[1]["title"]))[:max(1,min(int(limit),50))]:
            matches = [{"block":bid, "excerpt":matched_excerpt(visible,phrases,words), "url":self.link(n,bid)}
                       for _,bid,visible in ranks]
            results.append({**self.info(n),"score":round(total,2),"matches":matches,
                            "url":matches[0]["url"] if matches else self.link(n)})
        return results

    def asset(self, raw):
        require(isinstance(raw,bytes) and 0 < len(raw) <= MAX_IMAGE, "单张图片上限为 20 MiB")
        ext = asset_type(raw)
        if ext == "svg":
            raw = clean_svg(raw)
        key = hashlib.sha256(raw).hexdigest()+"."+ext
        if not (self.assets/key).exists():
            atomic(self.assets/key, raw)
        return key

    def asset_path(self, key):
        require(isinstance(key,str) and ASSET.fullmatch(key), "图片编号无效")
        p = self.assets/key
        require(p.is_file(), "找不到原图，请先导入")
        return p

    def block(self, data):
        require(isinstance(data,dict), "块应为对象")
        kind = data.get("kind","markdown")
        require(kind in ("markdown","aside","image"), "块类型可选 markdown、aside、image")
        b = {"id":uid("b"),"kind":kind}
        for name in ("key","label"):
            if data.get(name):
                b[name] = string(data[name],name,180)
        question = data.get("review_question")
        if question not in (None, ""):
            question = string(question, "自测问题", 280).strip()
            require(len(question.splitlines()) == 1, "请用一行写下自测问题")
            b["review_question"] = question
        excluded = data.get("review_excluded", False)
        require(isinstance(excluded, bool), "自测排除设置须为布尔值")
        if excluded:
            b["review_excluded"] = True
        if kind == "image":
            self.asset_path(data.get("asset"))
            b.update(asset=data["asset"],caption=str(data.get("caption",""))[:2000],**layout(data))
        else:
            b["text"] = string(data.get("text"),"正文")
        return b

    def commit(self, n, *, previous_course=None):
        path = self.path(n["id"])
        new_note = not path.exists()
        n.pop("version",None)
        n["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        atomic(path, (json.dumps(n,ensure_ascii=False,indent=2)+"\n").encode())
        if (self.root / "previews").is_dir():
            from .preview import refresh_cached_previews
            courses = [n["course"]] if new_note else []
            if previous_course is not None:
                courses = [previous_course, n["course"]]
            refresh_cached_previews(self, n["id"], courses)

    def receipt(self, n, created=(), existing=(), focus=None, status="saved"):
        anchor = focus or next(iter(created),None) or next(iter(existing),None)
        return {"status":status,"path":" → ".join(n[k] for k in ("course","chapter","title")), "note_id":n["id"], "notebook_id":notebook_id(n["course"]), "version":self.read(n["id"])["version"],"added":list(created),"existing":list(existing),"url":self.link(n,anchor)}

    def create(self, course, chapter, title, blocks=None, aliases=None, conventions=None, paper="ruled", notebook=None):
        fields = {k:string(v,k,180).strip() for k,v in dict(course=course,chapter=chapter,title=title).items()}
        require(paper in ("ruled","grid"),"纸型无效")
        for group in (aliases or [], conventions or []):
            require(isinstance(group,list) and len(group)<=100 and all(isinstance(v,str) and 0<len(v)<=1000 for v in group),"别名或符号约定格式无效")
        with write_lock(self.root):
            notes = self.all()
            books = build_shelf(self._shelf_records(), notes, self.port)
            labels = course_labels(books)
            if notebook is not None:
                target = resolve_book(notebook, books, labels)
                course_key = canonical(fields["course"])
                require(target["id"] in labels.get(course_key, set()) or course_key == target["id"],
                        f"课程「{fields['course']}」与选定的课程本「{target['course']}」不一致")
            else:
                target = resolve_book(fields["course"], books, labels, required=False)
            if target:
                fields["course"] = target["course"]
            for n in notes:
                if all(canonical(n[k]) == canonical(v) for k,v in fields.items()):
                    return self.receipt(n,status="already_exists")
            built = [self.block(b) for b in (blocks or [])]
            n = {"format":1,"id":uid("n"),**fields,"aliases":aliases or [],"conventions":conventions or [],"paper":paper,"blocks":built}
            self.commit(n)
            return self.receipt(n,[b["id"] for b in built],status="created")

    def move_note(self, note_id, version, notebook, chapter=None):
        if chapter is not None:
            chapter = string(chapter, "章节", 180).strip()
        with write_lock(self.root):
            n = self.read(note_id)
            self.check(n, version)
            notes = self.all()
            books = build_shelf(self._shelf_records(), notes, self.port)
            target = resolve_book(notebook, books, course_labels(books))
            chapter = n["chapter"] if chapter is None else chapter
            if n["course"] == target["course"] and n["chapter"] == chapter:
                return self.receipt(n, status="already_present")
            for other in notes:
                collision = (other["id"] != note_id and notebook_id(other["course"]) == target["id"]
                             and canonical(other["chapter"]) == canonical(chapter)
                             and canonical(other["title"]) == canonical(n["title"]))
                require(not collision, "目标章节已有同名笔记，请先核对或选择其他章节")
            previous_course = n["course"]
            n.update(course=target["course"], chapter=chapter)
            self.commit(n, previous_course=previous_course)
            return self.receipt(n, status="moved")

    @staticmethod
    def check(n, expected):
        if n["version"] != expected:
            raise Conflict("笔记已更新。请重新读取这一节，核对改动后再保存。")

    @staticmethod
    def position(n, after):
        if not after:
            return 0
        for i,b in enumerate(n["blocks"]):
            if b["id"] == after:
                return i+1
        raise ValueError("落笔位置已经改变，请重新读取")

    def insert(self, note_id, version, after, blocks):
        require(isinstance(blocks,list) and 1<=len(blocks)<=100, "每次插入 1 至 100 块")
        with write_lock(self.root):
            n = self.read(note_id)
            existing, additions, ordered = [], [], []
            for raw in blocks:
                b = self.block(raw)
                match = next((x for x in n["blocks"]+additions if
                    (b.get("key") and canonical(x.get("key",""))==canonical(b["key"])) or
                    (b.get("asset") and x.get("asset")==b["asset"]) or
                    ("text" in b and canonical(b["text"])==canonical(x.get("text","")))),None)
                if match:
                    existing.append(match["id"])
                    ordered.append((match, False))
                else:
                    additions.append(b)
                    ordered.append((b, True))
            if not additions:
                return self.receipt(n,existing=existing,status="already_present")
            self.check(n,version)
            i = self.position(n,after)
            for item, is_new in ordered:
                if is_new:
                    n["blocks"].insert(i,item)
                    i += 1
                elif i < len(n["blocks"]) and n["blocks"][i]["id"] == item["id"]:
                    # A partly recorded sequence keeps its existing first block before new material.
                    i += 1
            self.commit(n)
            return self.receipt(n,[b["id"] for b in additions],existing)

    def edit(self, note_id, version, block_id, changes):
        with write_lock(self.root):
            n = self.read(note_id)
            self.check(n,version)
            i = self.position(n,block_id)-1
            require(i>=0 and isinstance(changes,dict),"请选择要编辑的块")
            old = n["blocks"][i]
            allowed = {"label","review_question","review_excluded"}
            allowed.update(("caption","align","width","strokes") if old["kind"]=="image" else ("text",))
            require(set(changes)<=allowed, "包含不能局部修改的字段")
            new = self.block({**old,**changes})
            new["id"] = old["id"]
            n["blocks"][i] = new
            self.commit(n)
            return self.receipt(n,focus=block_id)

    def arrange(self, note_id, version, block_id, after=None, remove=False):
        with write_lock(self.root):
            n = self.read(note_id)
            self.check(n,version)
            require(block_id and (remove or block_id!=after),"请选择另一个落笔位置")
            b = n["blocks"].pop(self.position(n,block_id)-1)
            if not remove:
                n["blocks"].insert(self.position(n,after), b)
            elif "arrows" in n:
                n["arrows"] = [a for a in n["arrows"] if block_id not in (a["source"], a["target"])]
            self.commit(n)
            return self.receipt(n,focus=None if remove else block_id)

    def arrow(self, note_id, version, source=None, target=None, label="", side="right",
              arrow_id=None, remove=False):
        """A directional link between real blocks. Geometry is recomputed after pagination."""
        with write_lock(self.root):
            n = self.read(note_id)
            arrows = n.setdefault("arrows", [])
            old = next((a for a in arrows if a["id"] == arrow_id), None)
            if remove:
                require(arrow_id, "请选择要删除的长箭头")
                if not old:
                    return {**self.receipt(n,status="already_absent"),"arrow_id":arrow_id}
                self.check(n,version)
                arrows.remove(old)
                self.commit(n)
                return {**self.receipt(n,focus=old["source"],status="removed"),"arrow_id":arrow_id}
            require(not arrow_id or old, "这支箭头已经被删除，请重读笔记")
            ids = {b["id"] for b in n["blocks"]}
            require(source in ids and target in ids and source != target, "请选择本篇笔记中两个不同的内容块")
            require(side in ("left","right"), "请选择左页边或右页边")
            require(isinstance(label,str) and len(label.strip()) <= 16, "箭头标签最多 16 个字")
            fields = dict(source=source,target=target,label=label.strip(),side=side)
            pair = next((a for a in arrows if (a["source"],a["target"]) == (source,target)), None)
            if pair and (not arrow_id or (pair is old and all(old.get(k)==v for k,v in fields.items()))):
                return {**self.receipt(n,focus=source,status="already_present"),"arrow_id":pair["id"]}
            require(not pair or pair is old, "这两个位置之间已经有同向箭头")
            self.check(n,version)
            if old:
                old.update(fields)
            else:
                old = {"id":uid("a"), **fields}
                arrows.append(old)
            self.commit(n)
            return {**self.receipt(n,focus=source),"arrow_id":old["id"]}

    def settings(self, note_id, version, paper=None, handwriting=None):
        require(paper is not None or handwriting is not None, "请选择纸型或字迹")
        require(paper is None or paper in ("ruled","grid"),"纸型无效")
        require(handwriting is None or handwriting in ("handwritten","neat"),"字迹无效")
        with write_lock(self.root):
            n = self.read(note_id)
            self.check(n,version)
            if paper is not None:
                n["paper"] = paper
            if handwriting is not None:
                n["handwriting"] = handwriting
            self.commit(n)
            return self.receipt(n)
