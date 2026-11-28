"""Exercise the subject shelf and verify the contents of the two browser PDF downloads."""
import sys
import tempfile
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
from acceptance import Vault, browser_check


def check(directory):
    vault = Vault(directory / "vault")
    physics = vault.create("大学物理", "电磁学", "密度", [
        {"text": "PHYSNOTETAG · 电荷密度由单位体积中的电荷量确定。"},
        {"text": "先确定观察对象，再规定参考方向，逐步计算。" * 90},
        {"text": "备注 · 约定边界量的方向。"},
    ])
    energy = vault.create("大学物理", "静电场", "电势能", [{"text":"ENERGYNOTETAG · 电势能的参考点。"}])
    probability = vault.create("概率论", "二维随机变量", "密度", [{"text":"PROBNOTETAG · 联合密度曲面下的体积。"}])

    result = browser_check(vault, physics["note_id"], physics["added"][-1], directory, mode="bookshelf",
                           viewport={"width":390, "height":844}, energy=energy["note_id"],
                           probability=probability["note_id"])
    markers = {"PHYSNOTETAG", "ENERGYNOTETAG", "PROBNOTETAG", "COMPLEXNOTETAG"}
    for filename, expected in [("physics.pdf", {"PHYSNOTETAG", "ENERGYNOTETAG"}), ("all.pdf", markers)]:
        with pymupdf.open(directory / filename) as document:
            text = "".join("".join(page.get_text().split()) for page in document)
            found = {mark for mark in markers if mark in text}
            assert found == expected, (filename, found, expected)
            result[filename] = len(document)
    print(result)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
