"""Build the published sample in an empty vault, or copy the finished example to a fresh notebook."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from inkbook.api import dispatch
from inkbook.store import Vault
from seed import seed
from acceptance import EXPLANATION, CAPTION, WAVE_LABEL, WAVE_CAPTION, REGION, MATH_NOTE


def add_example_arrows(v,note_id):
    note=v.read(note_id)
    ids={b.get("key"):b["id"] for b in note["blocks"]}
    first=v.arrow(note_id,note["version"],ids["rc-lp-cutoff"],ids["rc-lp-example-wave-4fc"],"看波形","left")
    return v.arrow(note_id,first["version"],ids["rc-lp-hf-capacitor-divider"],
                   ids["rc-lp-circuit-topology"],"见接线图","right")


def build(v):
    seed(v)
    for course in ("大学物理", "复变函数"):
        v.create_notebook(course)
    low=v.read(v.search("一阶 RC 低通")[0]["id"])
    cutoff=next(b for b in low["blocks"] if b.get("key")=="rc-lp-cutoff")
    circuit=dispatch(v,"diagram",{"template":"rc-lowpass"})["asset"]
    wave=dispatch(v,"image",{"path":str(ROOT/"examples/scope-waveform.png")},local=True)["asset"]
    result=v.insert(low["id"],low["version"],cutoff["id"],[EXPLANATION,
        {"kind":"image","key":"rc-lp-example-wave-4fc","label":WAVE_LABEL,"asset":wave,"caption":WAVE_CAPTION,"width":82,
         "strokes":[{"tool":"arrow","color":"#b34e38","weight":.004,"points":[[.79,.23],[.72,.49]]}]},
        {"kind":"image","key":"rc-lp-circuit-topology","asset":circuit,"caption":CAPTION,"width":85}])
    add_example_arrows(v,result["note_id"])
    prob=v.read(v.search("联合密度")[0]["id"])
    zone=dispatch(v,"diagram",{"svg":REGION})["asset"]
    v.create(prob["course"],prob["chapter"],"两个均匀变量之和",[MATH_NOTE,
        {"kind":"image","key":"uniform-sum-domain-figure","asset":zone,"caption":"阴影是单位正方形中满足 x + y ≤ z 的点。","width":80}],
        aliases=["三角形积分区域","和的分布"],paper="grid")
    return low["id"]


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="在空目录建立可编辑的四篇教学示例")
    cli.add_argument("directory",nargs="?",type=Path,default=ROOT/"notebooks")
    v=Vault(cli.parse_args().directory)
    nid=build(v)
    print("已生成四本课程笔记本，其中模拟电路和概率论各有两篇笔记。低通示例编号为 "+nid+"，位置在 "+str(v.root))
