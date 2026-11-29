"""Exercise photo selection, smaller type and the same private font in Chromium, PDF and PNG."""
import sys
import tempfile
from pathlib import Path

import pymupdf
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from acceptance import Vault, browser_check
from inkbook.exporter import export_bytes
from inkbook.glyphs import build, trace
from inkbook.preview import write_note_preview
from test_lettering import example_crop


def check(root):
    vault = Vault(root / "vault")
    note = vault.create("数学", "向量", "向量 V", [{"text":r"向量 $V$ 的长度与 $\frac{1}{2}$。"}])
    nid = note["note_id"]
    photo = root / "specimen.png"
    photo.write_bytes(example_crop())
    font = root / "sample.ttf"
    with Image.open(photo) as image:
        font.write_bytes(build({"V": trace("V", image)})[0])
    result = browser_check(vault, nid, note["added"][0], root, mode="lettering", crop=str(photo),
                           font=str(font), snapshot=write_note_preview(vault, nid).as_uri(),
                           viewport={"width":390,"height":844})
    with pymupdf.open(stream=export_bytes(vault, {"note_id":nid}), filetype="pdf") as doc:
        assert any("InkbookHandSamples" in f[3] for f in doc[0].get_fonts())
        assert "向量" in doc[0].get_text()
    png = root / "page.png"
    png.write_bytes(export_bytes(vault, {"format":"png","note_id":nid}))
    with Image.open(png) as image:
        assert image.width>600 and image.height>850
    print(result)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
