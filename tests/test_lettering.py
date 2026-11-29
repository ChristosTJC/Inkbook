import base64
import io
import tempfile
import unittest
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

from inkbook.api import dispatch
from inkbook.lettering import profile, stylesheet, update
from inkbook.preview import write_note_preview
from inkbook.store import Vault


def example_crop():
    picture = Image.new("RGB", (72, 64), "white")
    ImageDraw.Draw(picture).line([(7,8), (27,57), (64,7)], fill="black", width=4)
    out = io.BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


class LetteringTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.v = Vault(self.tmp.name)

    def test_samples_merge_without_rewriting_notes_or_sharing_between_vaults(self):
        v = self.v
        result = v.create("线性代数", "向量", "V", [{"text":"向量 $V$"}])
        old = v.path(result["note_id"]).read_bytes()
        snapshot = write_note_preview(v, result["note_id"])
        raw = base64.b64encode(example_crop()).decode()
        first = dispatch(v, "lettering", {"crops":{"V":raw}, "scale":88})
        cfg = update(Vault(v.root), crops={"甲":raw})
        self.assertEqual(cfg["characters"], "V甲")
        self.assertEqual(cfg["scale"], 88)
        with TTFont(stylesheet(v).parent / cfg["samples"]) as font:
            self.assertEqual(set(font.getBestCmap()), {ord("甲"),ord("V")})
        self.assertIn('id="inkbook-lettering"', snapshot.read_text(encoding="utf-8"))
        self.assertEqual(v.path(result["note_id"]).read_bytes(), old)
        self.assertEqual(profile(Vault(v.root / "another"))["characters"], "")
        uploaded = update(v, local=True, font_path=stylesheet(v).parent / first["samples"])
        self.assertTrue(uploaded["font_name"])
        update(v, enabled=False)
        self.assertNotIn(b"@font-face", stylesheet(v).read_bytes())
        self.assertEqual(profile(v)["characters"], "V甲")
        update(v, enabled=True)
        self.assertIn(b"@font-face", stylesheet(v).read_bytes())

    def test_invalid_input_preserves_the_active_style(self):
        update(self.v, scale=85)
        saved = stylesheet(self.v).read_bytes()
        for args in ({"scale":1}, {"enabled":"no"}, {"font_path":"on-the-server.ttf"},
                     {"font_data":"aGVsbG8="}, {"photo_path":"other.jpg","boxes":{"V":[0,0,64,64]}}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                dispatch(self.v, "lettering", args)
        self.assertEqual(stylesheet(self.v).read_bytes(), saved)

    def test_exif_oriented_photo_coordinates_and_counters(self):
        v = self.v
        photo = Image.new("RGB", (40, 80), "white")
        ImageDraw.Draw(photo).ellipse((3, 42, 35, 75), outline="black", width=4)
        exif = Image.Exif()
        exif[274] = 6
        path = Path(self.tmp.name) / "sample.jpg"
        photo.save(path, exif=exif)
        cfg = update(v, local=True, photo_path=path, boxes={"0":[0,0,39,40]})
        with TTFont(stylesheet(v).parent / cfg["samples"]) as f:
            self.assertEqual(f["glyf"][f.getBestCmap()[ord("0")]].numberOfContours, 2)
