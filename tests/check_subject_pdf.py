"""Exercise the real Chromium exports. Install PyMuPDF to inspect the resulting PDFs."""
import sys
import tempfile
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inkbook.exporter import export_bytes
from inkbook.store import Vault


def rejects(vault, args, reason):
    try:
        export_bytes(vault, args)
    except ValueError as error:
        assert reason in str(error), (args, str(error))
    else:
        raise AssertionError(f"Unexpectedly exported {args}")


def check(vault):
    physics = vault.create_notebook("大学物理", aliases=["物理A"])
    vault.create_notebook("复变函数")
    notes = vault.create("大学物理", "01 基本原理", "典型例题", [
        {"text": "PHYSTART 电场强度的方向以正试探电荷的受力方向为准。"},
        {"text": "\n\n".join(f"第{i}题：沿电场方向移动，核对电势能的变化。" for i in range(60))},
        {"text": "## 单位检查\n\nPHYEND 电场强度的单位是 N/C。"},
    ])
    source, target = notes["added"][0], notes["added"][-1]
    vault.arrow(notes["note_id"], notes["version"], source, target, "核对单位")
    vault.create("大学物理", "01 基本原理", "电势", [{"text": "PHIPOTENTIAL 电势取决于零点。"}])
    lab = vault.create("大学物理", "02 实验记录", "典型例题", [{"text": "PHYLAB 测量磁场。"}])
    other = vault.create("概率论", "01 基本原理", "典型例题", [{"text": "PROBONLY 计算条件概率。"}])

    for bad in ("", " ", None, "不存在的课"):
        for field in ("notebook", "course"):
            rejects(vault, {field: bad}, "课程本")
    rejects(vault, {"notebook": physics["id"], "course": "概率论"}, "不一致")
    rejects(vault, {"notebook": physics["id"], "note_id": other["note_id"]}, "不在")
    rejects(vault, {"course": "复变"}, "空本")

    with pymupdf.open(stream=export_bytes(vault, {"notebook": physics["id"], "course": "物理A"})) as pdf:
        assert pdf.metadata["title"] == "大学物理 · 页间"
        text = ["".join(page.get_text().split()) for page in pdf]
        assert not any("PROBONLY" in page for page in text)
        def page_of(marker):
            matches = [i for i, page in enumerate(text, 1) if marker in page]
            assert len(matches) == 1, (marker, matches)
            return matches[0]
        start, end, extra, last = map(page_of, ("PHYSTART", "PHYEND", "PHIPOTENTIAL", "PHYLAB"))
        assert start == 1 and start < end < extra < last == len(pdf)
        assert pdf.get_toc() == [
            [1, "01 基本原理", start], [2, "典型例题", start], [3, "单位检查", end],
            [2, "电势", extra], [1, "02 实验记录", last], [2, "典型例题", last],
        ], pdf.get_toc()
        destinations = pdf.resolve_names()
        assert destinations[source]["page"] + 1 == start
        assert destinations[target]["page"] + 1 == end
        print(f"大学物理合订本共 {len(pdf)} 页，书签与真实正文位置一致：{pdf.get_toc()}")

    png = export_bytes(vault, {"course": "大物", "format": "png", "page": last})
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    rejects(vault, {"course": "大物", "format": "png", "page": last + 1}, "页码")
    with pymupdf.open(stream=export_bytes(vault, {"note_id": lab["note_id"]})) as single:
        assert single.metadata["title"] == "典型例题 · 大学物理 · 页间"
        assert single.get_toc() == [[1, "典型例题", 1]]
    with pymupdf.open(stream=export_bytes(vault, {})) as all_notes:
        roots = [row for row in all_notes.get_toc() if row[0] == 1]
        assert roots == [[1, "大学物理", 1], [1, "概率论", last + 1]], roots
        assert "PROBONLY" in all_notes[last].get_text()
    vault.create_notebook("大学物理学")
    rejects(vault, {"course": "大物"}, "多本")
    print("跨科同名、课程简称、空本、冲突范围、长箭头、按科 PNG、单篇及整库导出通过。")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Vault(tmp))
