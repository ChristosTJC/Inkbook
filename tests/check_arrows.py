"""Verify hand lettering, margin arrows, named destinations and reflow in the real editor."""
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"examples"))
from acceptance import Vault, browser_check


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        vault=Vault(tmp)
        result=vault.create("模拟电路","预览回归","页边手记",[
            {"key":"formula","label":"电容分压","text":"设输出取在电容两端，输入为正弦稳态。\n"+r"$$f_c=\frac{1}{2\pi RC}$$"},
            {"key":"why","label":"为什么衰减","text":"频率升高，电容容抗变小，分得的电压随之减小。"}])
        print(browser_check(vault,result["note_id"],result["added"][0],Path(tmp),
                            mode="arrows",target=result["added"][1]))
