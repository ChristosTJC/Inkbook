"""Private, vault-wide paper typography shared by the reader, snapshots and export."""
import base64
import hashlib
import io
import json
import re
from pathlib import Path

from .store import Conflict, atomic, require, uid, write_lock


EMPTY_FACE = {"font": None, "font_name": "", "samples": None, "characters": ""}
DEFAULT = {"scale": 100, "enabled": True, **EMPTY_FACE}
MAX_FONT = 20 * 1024 * 1024
FONT_NAME = re.compile(r"[0-9a-f]{64}\.(ttf|otf)")
SOURCE_DETAILS = {"font": "font_name", "samples": "characters"}


def stylesheet(v):
    return v.root / "handwriting" / "paper.css"


def available_name(base, taken):
    base = base[:60] or "我的字迹"
    name = base
    number = 2
    while name.casefold() in taken:
        suffix = f" {number}"
        name = base[:60-len(suffix)] + suffix
        number += 1
    return name


def legacy_faces(directory, cfg):
    active = {"id": "personal", "name": cfg["font_name"][:60] or "我的字迹",
              **{key: cfg[key] for key in EMPTY_FACE}}
    faces = [active]
    taken = {active["name"].casefold()}
    try:
        from fontTools.ttLib import TTFont, TTLibError
    except ImportError:
        return faces
    for path in sorted(directory.iterdir()):
        if not FONT_NAME.fullmatch(path.name) or path.name in (active["font"], active["samples"]):
            continue
        # Each crop edit used to leave a cumulative TTF here. List independent imports only.
        try:
            with TTFont(path, lazy=True) as font:
                if font["name"].getDebugName(6) == "InkbookHandSamples-Regular":
                    continue
                family = font["name"].getDebugName(1) or "个人字体"
        except (KeyError, OSError, ValueError, TTLibError):
            continue
        name = available_name(family, taken)
        faces.append({**EMPTY_FACE, "id": "import-" + path.stem[:32], "name": name,
                      "font": path.name, "font_name": family[:100]})
        taken.add(name.casefold())
    return faces


def profile(v):
    cfg = {**DEFAULT, "active_profile": None, "profiles": []}
    try:
        with stylesheet(v).open(encoding="utf-8") as f:
            header = f.readline()
    except FileNotFoundError:
        return cfg
    stored = json.loads(header.removeprefix("/*").rstrip().removesuffix("*/"))
    cfg.update(stored)
    if "profiles" not in stored and (cfg["samples"] or cfg["font"]):
        cfg["active_profile"] = "personal"
        cfg["profiles"] = legacy_faces(stylesheet(v).parent, cfg)
    # Older clients can still append samples to the active face through the flat settings.
    for face in cfg["profiles"]:
        if face["id"] == cfg["active_profile"]:
            face.update({k: cfg[k] for k in EMPTY_FACE})
            break
    return cfg


def select_face(cfg, profile_id, profile_name, new_profile, has_content, family):
    face_id = profile_id or (uid("style") if new_profile else cfg["active_profile"] or "personal")
    face = next((item for item in cfg["profiles"] if item["id"] == face_id), None)
    if face is None:
        require(profile_id is None or new_profile, "找不到这套字迹，请重新打开字迹列表")
        require(has_content, "请先添加一个字形或导入字体文件，再保存这套字迹")
    elif new_profile and profile_name is not None:
        require(profile_name == face["name"], "这套字迹已改名，请重新打开字迹列表")
    taken = {item["name"].casefold() for item in cfg["profiles"] if item["id"] != face_id}
    if profile_name is None and face is None:
        profile_name = available_name(family, taken)
    if profile_name is not None:
        require(profile_name.casefold() not in taken, "已有同名字迹，请换个名称")
    if face is None:
        face = {"id": face_id, **EMPTY_FACE}
        cfg["profiles"].append(face)
    if profile_name is not None:
        face["name"] = profile_name
    return face


def change_sources(face, changes, directory):
    removed = face.setdefault("removed_sources", {})
    for key, command in changes.items():
        require(key in SOURCE_DETAILS and isinstance(command, dict) and len(command) == 1,
                "请选择要移除或恢复的字体或采字")
        action, expected = next(iter(command.items()))
        require(action in ("remove", "restore") and isinstance(expected, str) and FONT_NAME.fullmatch(expected),
                "请先读取这套字迹的当前记录")
        detail = SOURCE_DETAILS[key]
        current = face[key]
        backup = removed.get(key, {})
        if action == "remove":
            if current is None and backup.get(key) == expected:
                continue
            if current != expected:
                raise Conflict("这套字迹已更改，请重新打开面板再移除")
            removed[key] = {key: current, detail: face[detail]}
            face.update({key: None, detail: ""})
        else:
            if current == expected:
                continue
            if current is not None or backup.get(key) != expected:
                raise Conflict("这套字迹已更改，请重新打开面板再恢复")
            require((directory / expected).is_file(), "笔记库中找不到原字迹文件，请重新导入")
            face.update(removed.pop(key))


def save_font(directory, data, suffix):
    name = hashlib.sha256(data).hexdigest() + "." + suffix
    if not (directory / name).exists():
        atomic(directory / name, data)
    return name


def css(v, cfg):
    # Metadata and rendering rules change in one atomic replace. Embedding fonts here also
    # lets file:// previews render on browsers which restrict cross-file font requests.
    header = json.dumps(cfg, ensure_ascii=True, separators=(",", ":")).replace("/", r"\u002f")
    chunks = ["/*" + header + "*/"]
    faces = []
    if cfg["enabled"]:
        for key, family in (("samples", "Inkbook Samples"), ("font", "Inkbook Personal")):
            name = cfg[key]
            if not name:
                continue
            require(FONT_NAME.fullmatch(name), "个人字迹文件记录无效")
            raw = (stylesheet(v).parent / name).read_bytes()
            ext = name.rsplit(".", 1)[1]
            encoded = base64.b64encode(raw).decode("ascii")
            chunks.append(f'@font-face{{font-family:"{family}";src:url(data:font/{ext};base64,{encoded});font-display:block}}')
            faces.append(f'"{family}"')
    faces.extend(['"Long Cang"', "var(--hand)"])
    chunks.append(f':root{{--inkbook-scale:{cfg["scale"]/100:g};--inkbook-hand:{",".join(faces)}}}')
    if cfg["enabled"] and cfg["samples"]:
        for role, fallback in (("upright", "KaTeX_Main"), ("italic", "KaTeX_Math")):
            chunks.append(f'.handwritten .katex .ink-{role}{{font-family:"Inkbook Samples",{fallback},serif;font-synthesis:none}}')
    return ("\n".join(chunks) + "\n").encode()


def decode(value, limit):
    require(isinstance(value, str) and 0 < len(value) <= (limit + 2) // 3 * 4, "文件为空或过大")
    raw = base64.b64decode(value, validate=True)
    require(0 < len(raw) <= limit, "文件为空或过大")
    return raw


def imported_font(raw):
    from fontTools.ttLib import TTFont, TTLibError
    try:
        require(raw[:4] in (b"OTTO", b"\x00\x01\x00\x00", b"true"), "请选择 TTF 或 OTF 字体文件")
        with TTFont(io.BytesIO(raw)) as font:
            require(("glyf" in font or "CFF " in font or "CFF2" in font) and font.getBestCmap(),
                    "字体缺少可用的字形")
            return "otf" if raw.startswith(b"OTTO") else "ttf", (font["name"].getDebugName(1) or "个人字体")[:100]
    except (TTLibError, KeyError, OSError) as exc:
        raise ValueError("无法读取字体，请选择完整的 TTF 或 OTF 文件") from exc


def photo_samples(photo_path, boxes):
    """Boxes use EXIF-corrected source pixels. Polygons can separate connected writing."""
    from PIL import Image, ImageDraw, ImageOps, ImageStat
    from .glyphs import trace
    require(isinstance(boxes, dict) and 0 < len(boxes) <= 96, "请给出照片中每个字的选区")
    with Image.open(photo_path) as source:
        require(source.width * source.height <= 60_000_000, "照片过大，请先裁出书写区域")
        image = ImageOps.exif_transpose(source).convert("RGB")
    result = {}
    for char, region in boxes.items():
        require(isinstance(region, list), "请给出像素坐标")
        if len(region) == 4 and all(type(x) is int for x in region):
            x, y, r, b = region
            require(0 <= x < r <= image.width and 0 <= y < b <= image.height, "选区超出照片")
            tile = image.crop(region)
        else:
            require(3 <= len(region) <= 60 and all(isinstance(p, list) and len(p) == 2 and
                    all(type(v) is int for v in p) and 0 <= p[0] < image.width and 0 <= p[1] < image.height
                    for p in region), "请使用矩形或多边形框选每个字")
            x, y = min(p[0] for p in region), min(p[1] for p in region)
            tile = image.crop((x, y, max(p[0] for p in region)+1, max(p[1] for p in region)+1))
            mask = Image.new("L", tile.size)
            ImageDraw.Draw(mask).polygon([(a-x, b-y) for a, b in region], fill=255)
            paper = tuple(ImageStat.Stat(tile).median)
            tile = Image.composite(tile, Image.new("RGB", tile.size, paper), mask)
        result[char] = trace(char, tile)
    return result


def update(v, *, scale=None, enabled=None, font_data=None, font_path=None, crops=None,
           photo_path=None, boxes=None, profile_id=None, profile_name=None, new_profile=False,
           source_changes=None, local=False):
    require(scale is None or type(scale) is int and 70 <= scale <= 120, "字号比例应为 70 到 120 的整数")
    require(enabled is None or type(enabled) is bool, "字迹开关无效")
    require(type(new_profile) is bool, "新建字迹参数无效")
    require(profile_id is None or isinstance(profile_id, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", profile_id),
            "字迹编号无效")
    if profile_name is not None:
        require(isinstance(profile_name, str), "请填写字迹名称")
        profile_name = profile_name.strip()
        require(0 < len(profile_name) <= 60 and profile_name.isprintable(), "字迹名称应为 1 到 60 个可显示的字符")
    require(local or font_path is None and photo_path is None, "请在浏览器中选择本地文件")
    require(not (font_data is not None and font_path is not None), "请选择一份字体")
    require((boxes is None) == (photo_path is None), "照片和选区需要一起提供")
    if source_changes is not None:
        require(isinstance(source_changes, dict) and source_changes and profile_id and not new_profile,
                "请指定要修改的已保存字迹")
        require("font" not in source_changes or (font_data is None and font_path is None),
                "已选择新字体，保存即可替换当前字体")
        require("samples" not in source_changes or (crops is None and photo_path is None),
                "请分别保存采字和移除或恢复操作")
    if not new_profile and all(value is None for value in (scale, enabled, font_data, font_path, crops,
                                                            photo_path, profile_id, profile_name)):
        return {**profile(v), "can_remove_sources": True}
    data = None
    family = ""
    if font_path is not None:
        path = Path(font_path)
        require(path.is_file() and path.stat().st_size <= MAX_FONT, "字体文件不存在或超过 20 MiB")
        data = path.read_bytes()
    if font_data is not None:
        data = decode(font_data, MAX_FONT)
    if data is not None:
        ext, family = imported_font(data)
    samples = photo_samples(photo_path, boxes) if photo_path is not None else {}
    if crops is not None:
        from PIL import Image
        from .glyphs import trace
        require(isinstance(crops, dict) and 0 < len(crops) <= 96, "每次可以添加 1 到 96 个字形")
        for char, value in crops.items():
            with Image.open(io.BytesIO(decode(value, 250_000))) as tile:
                require(tile.width * tile.height <= 1_000_000, "请裁出单字再导入")
                samples[char] = trace(char, tile.convert("RGB"))
    with write_lock(v.root):
        cfg = profile(v)
        directory = stylesheet(v).parent
        has_content = data is not None or bool(samples)
        if has_content or profile_id is not None or profile_name is not None or new_profile:
            face = select_face(cfg, profile_id, profile_name, new_profile, has_content, family)
            if source_changes:
                change_sources(face, source_changes, directory)
            if data is not None:
                uploaded = save_font(directory, data, ext)
                # Keep a previously imported typeface selectable even when its slot is reused.
                if face["font"] and face["font"] != uploaded and not any(
                    item is not face and item["font"] == face["font"] for item in cfg["profiles"]
                ):
                    taken = {item["name"].casefold() for item in cfg["profiles"]}
                    previous_name = available_name(face["font_name"], taken)
                    cfg["profiles"].append({**{k: face[k] for k in EMPTY_FACE}, "id": uid("style"), "name": previous_name})
                face.update(font=uploaded, font_name=family)
            if samples:
                from .glyphs import build
                raw, chars = build(samples, directory / face["samples"] if face["samples"] else None)
                face.update(samples=save_font(directory, raw, "ttf"), characters=chars)
            cfg.update({k: face[k] for k in EMPTY_FACE})
            cfg["active_profile"] = face["id"]
        if scale is not None:
            cfg["scale"] = scale
        if enabled is not None:
            cfg["enabled"] = enabled
        atomic(stylesheet(v), css(v, cfg))
        # Older offline receipts keep their original filename and anchor after migration.
        from .preview import write_note_preview
        for page in (v.root / "previews").glob("n-*.html"):
            if v.path(page.stem).is_file() and 'id="inkbook-lettering"' not in page.read_text(encoding="utf-8"):
                write_note_preview(v, page.stem)
    return {**cfg, "can_remove_sources": True}
