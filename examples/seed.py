"""Rebuild the starting point of the worked example in an explicitly empty vault."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from inkbook.store import Vault

LOW = [
    {"key":"rc-lp-setup","label":"电路与记号","text":r"理想电压源驱动串联的电阻 $R$ 和电容 $C$。输入电压 $u_i$ 加在整个支路两端，输出电压 $u_o$ 取在电容两端。以下按正弦稳态、输出端空载分析。"},
    {"key":"rc-lp-cutoff","label":"截止频率","text":r"$$f_c=\frac{1}{2\pi RC}$$"+"\n"+r"$f_c$ 的单位是 Hz，$R$ 用 Ω，$C$ 用 F。在 $f=f_c$ 时，输出幅值为低频通带幅值的 $1/\sqrt{2}$。"},
    {"key":"rc-lp-lab","label":"实验记录 · 读数口径","text":r"两路探头共地，CH1 接输入，CH2 接输出。两路都读取峰峰值 $U_{\rm pp}$，用 $U_{o,\rm pp}/U_{i,\rm pp}$ 比较幅值。"},
]
HIGH = [
    {"key":"rc-hp-setup","label":"输出取在哪里","text":r"输入端先串联电容 $C$，再经电阻 $R$ 接地。电阻上端是输出节点，输入与输出共用参考地。"},
    {"key":"rc-hp-cutoff","label":"传递函数与截止频率","text":r"$$H(j\omega)=\frac{j\omega RC}{1+j\omega RC},\qquad f_c=\frac{1}{2\pi RC}$$"+"\n"+r"$\omega=2\pi f$ 是角频率。上式假定理想信号源、输出空载。"},
    {"kind":"aside","key":"hp-my-margin","label":"我的旁注","text":"先圈定输出在哪个元件上，再写分压式。"},
]
PROB = [
    {"key":"joint-density","label":"从定义出发","text":r"设 $f_{X,Y}(x,y)$ 是随机变量 $X,Y$ 的联合密度。底面区域 $D$ 的概率，等于密度曲面在该区域上方围出的体积。"+"\n"+r"$$P\big((X,Y)\in D\big)=\iint_D f_{X,Y}(x,y)\,\mathrm{d}x\,\mathrm{d}y.$$"},
]
def seed(v):
    if v.catalog():
        raise ValueError("请选择一个空目录重放验收，当前目录已有笔记。")
    v.create("模拟电路","滤波器","一阶 RC 低通",LOW,["电容取样","低通滤波","RC low-pass"])
    v.create("模拟电路","滤波器","一阶 RC 高通",HIGH,["电阻取样","高通滤波","RC high-pass"])
    v.create("概率论","二维随机变量","联合密度与概率",PROB,["联合分布","密度曲面"],["区域记作 D；先写概率的定义，再画积分区域。"],paper="grid")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("directory",type=Path)
    seed(Vault(p.parse_args().directory))
