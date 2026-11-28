"""Editable notes and content-addressed original images. Every commit edits one note."""
import base64
import hashlib
import json
import math
import os
import re
import tempfile
import time
import unicodedata
import uuid
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree as ET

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


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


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
)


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
    return {i for i, variants in enumerate(SYNONYMS) if any(v in text for v in variants)}


def excerpt(block):
    return " ".join(str(block.get(k, "")) for k in ("label", "text", "caption", "key")).strip()


class Vault:
    def __init__(self, path=None, port=8765):
        self.root = Path(path or os.environ.get("INKBOOK_VAULT") or ROOT / "notebooks").resolve()
        self.notes = self.root / "notes"
        self.assets = self.root / "assets"
        self.port = int(port)

    def path(self, note_id):
        require(isinstance(note_id, str) and ID.fullmatch(note_id), "笔记编号无效")
        return self.notes / (note_id + ".json")

    def all(self):
        return [json.loads(p.read_bytes()) for p in sorted(self.notes.glob("*.json"))]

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
        return {k:n[k] for k in ("id", "course", "chapter", "title", "paper", "updated")}

    def catalog(self):
        return [self.info(n) for n in sorted(self.all(), key=lambda x:(x["course"], x["chapter"], x["title"]))]

    def context(self, note_id):
        n = self.read(note_id)
        convention = []
        for other in self.all():
            if other["course"] == n["course"]:
                for line in other.get("conventions", []):
                    if line not in convention:
                        convention.append(line)
        return {"arrows":[], "handwriting":"handwritten", **n,
                "course_conventions":convention, "url":self.link(n)}

    def search(self, query, related=None, limit=8):
        phrases = [string(query,"搜索内容",2000)] + list(related or [])
        require(len(phrases) <= 13 and all(isinstance(p,str) and len(p)<=2000 for p in phrases), "相关检索词无效")
        words = set.union(*(terms(p) for p in phrases))
        ideas = set.union(*(concepts(p) for p in phrases))
        def score(s):
            t = terms(s)
            shared = len(words & t)
            exact = any(canonical(p) in canonical(s) for p in phrases if p.strip())
            return 3.0*shared/(1+math.sqrt(len(t))) + 6*len(ideas & concepts(s)) + 5*exact
        found = []
        for n in self.all():
            ranks = sorted(((score(excerpt(b)),b) for b in n["blocks"]),key=lambda item:-item[0])
            hit = ranks[0][0] if ranks else 0
            total = 2.8*score(n["title"]) + 1.7*score(" ".join(n.get("aliases",[]))) + score(n["course"]+" "+n["chapter"]) + 1.2*hit
            if total:
                found.append({**self.info(n), "score":round(total,2), "matches":[{"block":b["id"],"excerpt":excerpt(b)[:210]} for s,b in ranks[:3] if s>0], "url":self.link(n)})
        return sorted(found, key=lambda x:(-x["score"],x["title"]))[:max(1,min(int(limit),50))]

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
        if kind == "image":
            self.asset_path(data.get("asset"))
            b.update(asset=data["asset"],caption=str(data.get("caption",""))[:2000],**layout(data))
        else:
            b["text"] = string(data.get("text"),"正文")
        return b

    def commit(self, n):
        n.pop("version",None)
        n["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        atomic(self.path(n["id"]), (json.dumps(n,ensure_ascii=False,indent=2)+"\n").encode())

    def receipt(self, n, created=(), existing=(), focus=None, status="saved"):
        anchor = focus or next(iter(created),None) or next(iter(existing),None)
        return {"status":status,"path":" → ".join(n[k] for k in ("course","chapter","title")), "note_id":n["id"], "version":self.read(n["id"])["version"],"added":list(created),"existing":list(existing),"url":self.link(n,anchor)}

    def create(self, course, chapter, title, blocks=None, aliases=None, conventions=None, paper="ruled"):
        fields = {k:string(v,k,180).strip() for k,v in dict(course=course,chapter=chapter,title=title).items()}
        require(paper in ("ruled","grid"),"纸型无效")
        for group in (aliases or [], conventions or []):
            require(isinstance(group,list) and len(group)<=100 and all(isinstance(v,str) and 0<len(v)<=1000 for v in group),"别名或符号约定格式无效")
        with write_lock(self.root):
            for n in self.all():
                if all(canonical(n[k]) == canonical(v) for k,v in fields.items()):
                    return self.receipt(n,status="already_exists")
            built = [self.block(b) for b in (blocks or [])]
            n = {"format":1,"id":uid("n"),**fields,"aliases":aliases or [],"conventions":conventions or [],"paper":paper,"blocks":built}
            self.commit(n)
            return self.receipt(n,[b["id"] for b in built],status="created")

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
            allowed = {"label","caption","align","width","strokes"} if old["kind"]=="image" else {"label","text"}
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
