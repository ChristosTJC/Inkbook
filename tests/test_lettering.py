import base64
import io
import tempfile
import unittest
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

from inkbook.api import dispatch
from inkbook.lettering import DEFAULT, css, profile, save_font, stylesheet, update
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

    def test_named_faces_keep_their_own_samples_when_switched_renamed_or_retried(self):
        raw = base64.b64encode(example_crop()).decode()
        first = update(self.v, profile_name="课堂手写", crops={"V": raw}, scale=88)["active_profile"]
        second = {"profile_id": "angles", "new_profile": True, "profile_name": "几何", "crops": {"甲": raw}}
        update(self.v, **second)
        retried = update(self.v, **second)
        self.assertEqual(len(retried["profiles"]), 2)
        self.assertEqual(retried["characters"], "甲")
        # A form left open on the first face adds there even after another tab switches.
        restored = update(Vault(self.v.root), profile_id=first, profile_name="模电手写", crops={"乙": raw})
        self.assertEqual(restored["characters"], "V乙")
        self.assertEqual(restored["scale"], 88)
        self.assertEqual(profile(self.v)["profiles"][0]["name"], "模电手写")
        saved = stylesheet(self.v).read_bytes()
        for args in ({"profile_name": "几何"}, {"profile_id": "missing"}, {"new_profile": True, "profile_name": "空白"}):
            with self.subTest(args=args), self.assertRaises(ValueError):
                update(self.v, **args)
        self.assertEqual(stylesheet(self.v).read_bytes(), saved)
        self.assertEqual(update(self.v, profile_id="angles")["characters"], "甲")

    def test_old_styles_recover_current_samples_and_previous_imported_fonts(self):
        raw = base64.b64encode(example_crop()).decode()
        first = update(self.v, crops={"V": raw})
        current = update(self.v, crops={"甲": raw})
        sheet = stylesheet(self.v)
        with TTFont(sheet.parent / first["samples"]) as font:
            names = font["name"]
            for record in names.names:
                if record.nameID in (1, 6):
                    names.setName("Lecture", record.nameID, record.platformID, record.platEncID, record.langID)
            data = io.BytesIO()
            font.save(data)
        imported = save_font(sheet.parent, data.getvalue(), "ttf")
        sheet.write_bytes(css(self.v, {k: current[k] for k in DEFAULT}))
        cfg = profile(Vault(self.v.root))
        self.assertEqual([item["name"] for item in cfg["profiles"]], ["我的字迹", "Lecture"])
        self.assertEqual(cfg["characters"], "V甲")
        second = cfg["profiles"][1]["id"]
        self.assertEqual(update(self.v, profile_id=second)["font"], imported)
        self.assertEqual(update(self.v, profile_id="personal", profile_name="课堂")["samples"], current["samples"])
        self.assertEqual(profile(Vault(self.v.root))["profiles"][0]["name"], "课堂")
        updated = update(self.v, profile_id=second, local=True, font_path=sheet.parent / first["samples"])
        previous = next(face for face in updated["profiles"] if face["font"] == imported)
        self.assertNotEqual(previous["id"], second)
        self.assertEqual(update(self.v, profile_id=previous["id"])["font_name"], "Lecture")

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
