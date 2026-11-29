"""Run a student's course self-test in Chromium against a disposable notebook."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples"))
from acceptance import Vault, browser_check
from inkbook.api import dispatch


def check(directory):
    vault = Vault(directory / "vault")
    circuit = vault.create("模拟电路", "滤波器", "频率升高时电容分压减小", [
        {"label":"为什么输出取在电容两端时高频会衰减？",
         "text":r"容抗 $|Z_C|=1/(2\pi fC)$ 随频率升高而变小，电容分到的电压也随之减小。"},
        {"review_question":"怎样判断一阶 RC 电路的截止频率？",
         "text":r"令 $|Z_C|=R$，解得 $f_c=1/(2\pi RC)$。"},
    ])
    probability = vault.create("概率论", "联合分布", "积分区域", [
        {"label":"积分域的边界由什么决定？", "text":"把题设支持域和事件条件在同一张图上取交集。"}
    ])
    original = vault.path(circuit["note_id"]).read_bytes()
    first, second = circuit["added"]
    result = browser_check(vault, circuit["note_id"], first, directory, mode="review",
                           viewport={"width":390, "height":844})
    states = {c["block_id"]: c["state"] for c in dispatch(vault, "review_deck", {"notebook":"模电"})["cards"]}
    assert states == {first:"again", second:"known"}
    other = dispatch(vault, "review_deck", {"notebook":"概率论"})["cards"]
    assert [(c["note_id"], c["state"]) for c in other] == [(probability["note_id"], "known")]
    assert vault.path(circuit["note_id"]).read_bytes() == original
    print(result)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
