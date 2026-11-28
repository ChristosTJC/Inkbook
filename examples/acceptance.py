"""Replay the RC and probability scenarios through independent MCP processes and the browser editor."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from inkbook.store import Vault
from inkbook.exporter import browser_path, driver
from seed import seed
from stdio_client import client

EXPLANATION={"kind":"markdown","key":"rc-lp-hf-capacitor-divider","label":"为什么高频会衰减",
    "text":r"电容的容抗大小为 $|Z_C|=1/(2\pi fC)$。频率 $f$ 越高，容抗越小；串联分压时，输入电压大部分落在电阻上，电容两端的电压幅值随之减小。输出正好取在电容两端，所以高频信号衰减。"}
CAPTION="输入加在整个 RC 支路，输出跨接电容，两路共用底部参考地。"
WAVE_LABEL="示例波形 · 同量程比较"
WAVE_CAPTION="仿真截图。输入频率为截止频率的 4 倍，输出幅值约为输入的 0.243 倍，且相位滞后。"
REGION=r'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 212"><title>单位正方形中 x+y≤z 的积分区域</title>
<path d="M85 172 L245 172 L245 12 L85 12 Z" fill="none" stroke="#889e8c" stroke-dasharray="5 5"/>
<path d="M85 172 L205 172 L85 52 Z" fill="#c3d9c6" stroke="#44745b" stroke-width="2"/>
<path d="M62 172 H278 M85 188 V7 M273 168 L278 172 L273 176 M81 12 L85 7 L89 12" fill="none" stroke="#324c49" stroke-width="2"/>
<g fill="#2f4b43" font-family="serif" font-size="16">
<text x="67" y="190">0</text><text x="201" y="192">z</text><text x="68" y="57">z</text><text x="239" y="192">1</text><text x="68" y="19">1</text><text x="286" y="177">x</text><text x="89" y="14">y</text><text x="112" y="151">D</text>
<text x="278" y="70">x + y = z</text><text x="278" y="100">0 &lt; z &lt; 1</text></g>
<path d="M268 67 H214 L149 116" fill="none" stroke="#b06e48" stroke-width="1.6"/></svg>'''
MATH_NOTE={"kind":"markdown","key":"uniform-sum-cdf-domains","label":"把不等式画到底面上",
"text":r"""设 $X,Y$ 独立且均服从 $U(0,1)$，记 $Z=X+Y$。单位正方形内的联合密度等于 1。
$$F_Z(z)=P(X+Y\le z)=\iint_{\{0\le x,y\le1,\;x+y\le z\}}1\,\mathrm dx\,\mathrm dy.$$
当 $0<z<1$，直线 $x+y=z$ 与两轴相交于 $(z,0)$、$(0,z)$。线下三角形两条直角边都长 $z$，面积为 $z^2/2$。
当 $1\le z<2$，右上角被排除的小三角形两条直角边都长 $2-z$，所求面积为 $1-(2-z)^2/2$。在 $z\le0$ 和 $z\ge2$ 时，分布函数分别为 0 和 1。"""}

def scenario(v,out):
    log={}
    with client(v) as call:
        found=call("search_notes",query="输出取在电容两端时为什么高频信号会衰减",related=["串联 RC 分压","滤波器"])
        log["initial_candidates"]=[x["title"] for x in found["results"]]
        low=call("read_note",note_id=found["results"][0]["id"])
        assert low["title"]=="一阶 RC 低通"
        high_search=call("search_notes",query="一阶 RC 高通")
        high=call("read_note",note_id=high_search["results"][0]["id"])
        assert high["id"]!=low["id"] and high["title"]=="一阶 RC 高通"
        before=v.path(high["id"]).read_bytes()
        formula=next(b for b in low["blocks"] if b.get("key")=="rc-lp-cutoff")
        existing={b["id"]:b for b in low["blocks"]}
        template=call("draw_diagram",template="rc-lowpass")
        diagram={"kind":"image","key":"rc-lp-circuit-topology","asset":template["asset"],"caption":CAPTION,"width":85}
        saved=call("insert_blocks",note_id=low["id"],version=low["version"],after=formula["id"],blocks=[EXPLANATION,diagram])
        assert len(saved["added"])==2
        now=call("read_note",note_id=low["id"])
        assert all(b==existing[b["id"]] for b in now["blocks"] if b["id"] in existing)
        i=next(i for i,b in enumerate(now["blocks"]) if b["id"]==formula["id"])
        assert [b["id"] for b in now["blocks"][i+1:i+3]]==saved["added"]
        retry=call("insert_blocks",note_id=low["id"],version=now["version"],after=formula["id"],blocks=[
            {**EXPLANATION,"text":"频率越高，电容分得的电压越小，所以输出受抑制。"},diagram])
        assert retry["status"]=="already_present" and retry["version"]==now["version"] and len(retry["existing"])==2
        log["repeat"]=retry["status"]
    # New transport, new server process, no note ID or block ID carried into the search.
    with client(v) as call:
        fresh=call("search_notes",query="把这张示例波形截图贴到 RC 低通的解释下面")
        target=call("read_note",note_id=fresh["results"][0]["id"])
        explanation=next(b for b in target["blocks"] if b.get("label")=="为什么高频会衰减")
        image=call("import_image",path=str(out/"scope-waveform.png"))
        placed=call("insert_blocks",note_id=target["id"],version=target["version"],after=explanation["id"],blocks=[
            {"kind":"image","key":"rc-lp-example-wave-4fc","label":WAVE_LABEL,"asset":image["asset"],"caption":WAVE_CAPTION,"width":88}])
        assert placed["note_id"]==low["id"]
        check=call("read_note",note_id=target["id"])
        j=next(i for i,b in enumerate(check["blocks"]) if b["id"]==explanation["id"])
        assert check["blocks"][j+1]["id"]==placed["added"][0]
        assert v.asset_path(image["asset"]).read_bytes()==(out/"scope-waveform.png").read_bytes()
        log["new_session_anchor"]=explanation["label"]
        log["source_image_sha256"]=hashlib.sha256((out/"scope-waveform.png").read_bytes()).hexdigest()
    with client(v) as call:
        found=call("search_notes",query="两个独立均匀随机变量的和，怎样画积分区域",related=["联合密度","单位正方形上方的概率体积"])
        prior=call("read_note",note_id=found["results"][0]["id"])
        assert prior["course"]=="概率论" and prior["course_conventions"]
        d=call("draw_diagram",svg=REGION)
        other=call("create_note",course=prior["course"],chapter=prior["chapter"],title="两个均匀变量之和",paper="grid",
            aliases=["三角形积分区域","和的分布","两个独立均匀变量"],blocks=[MATH_NOTE,{"kind":"image","key":"uniform-sum-domain-figure","asset":d["asset"],"caption":"阴影是单位正方形中满足 x + y ≤ z 的点。","width":80}])
        log["other_course"]=other["path"]
    assert v.path(high["id"]).read_bytes()==before
    log["unchanged_highpass_sha256"]=hashlib.sha256(before).hexdigest()
    return low["id"],placed["added"][0],log

def browser_check(v, note, block, out, mode="visual", **extra):
    node, package = driver()
    spec = {"python":sys.executable, "vault":str(v.root), "browser":browser_path(), "mode":mode,
            "note":note, "block":block, "out":str(out.resolve()), **extra}
    result = subprocess.run([node, str(ROOT/"tests/browser_acceptance.cjs"), str(package)],
                            input=json.dumps(spec), text=True, encoding="utf-8", stdout=subprocess.PIPE,
                            timeout=210, check=True)
    return json.loads(result.stdout)


def run(directory, out):
    v=Vault(directory,8765)
    seed(v)
    out.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(ROOT/"examples/scope-waveform.png",out/"scope-waveform.png")
    low, block, log=scenario(v,out)
    log.update(browser_check(v,low,block,out))
    log["output_files"]=[p.name for p in sorted(out.iterdir()) if p.is_file()]
    (out/"acceptance.json").write_text(json.dumps(log,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(log,ensure_ascii=False,indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description="重放 RC 笔记闭环验收，笔记目录须为空")
    p.add_argument("--vault",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    run(args.vault,args.out)
