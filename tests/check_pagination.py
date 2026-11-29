"""One long paragraph and table must split without losing CJK text, cells or mathematics."""
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"examples"))
from acceptance import browser_check, Vault


def main():
    with tempfile.TemporaryDirectory() as tmp:
        v=Vault(tmp,8765)
        paragraph="".join(f"第{i:03d}个位置都要留下。" for i in range(140))
        table="| 观察 | 记号 |\n|---|---|\n"+"\n".join(f"|观测{i:03d}| $x_{{{i}}}$ |" for i in range(75))
        rows=[{"text":paragraph},{"text":r"$$\int_0^1\sqrt{1-x^2}\,\mathrm{d}x,\quad\begin{pmatrix}1&0\\-1&2\end{pmatrix}\vec v$$"},{"text":table}]
        n=v.create("数学","排版回归","习题 5.2.1 · 积分、矩阵与长内容的逐步推导及适用条件",rows)
        result=browser_check(v,n["note_id"],n["added"][0],Path(tmp),mode="pagination",paragraph=paragraph)
        print(result)


if __name__=="__main__":
    main()
