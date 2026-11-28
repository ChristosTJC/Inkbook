"""Render the small series-path Circuitikz example bundled from Panache."""
import math
import re
from xml.etree.ElementTree import Element, SubElement, tostring

from .store import ROOT


def rc_diagram():
    src = (ROOT / "templates" / "rc-lowpass.circuitikz").read_text(encoding="utf-8")
    elements = re.findall(r"to\[([VRC]),l=\$([^$]+)\$\]\s*\+\+\(([-.\d]+),([-.\d]+)\)", src)
    if [x[0] for x in elements] != ["V","R","C"]:
        raise ValueError("RC 模板的串联元件无效")
    svg = Element("svg", {"xmlns":"http://www.w3.org/2000/svg","viewBox":"0 0 620 204"})
    SubElement(svg,"title").text = "一阶 RC 低通。输入为交流电压源，输出在电容两端，底边为公共参考地。"
    ink, accent = "#294844", "#a45232"
    layer = SubElement(svg,"g",{"fill":"none","stroke":ink,"stroke-width":"2.8","stroke-linecap":"round","stroke-linejoin":"round"})
    def line(x1,y1,x2,y2):
        SubElement(layer,"line",dict(zip(("x1","y1","x2","y2"),map(str,(x1,y1,x2,y2)))))
    def text(x,y,label,color=ink,size=23):
        SubElement(svg,"text",{"x":str(x),"y":str(y),"fill":color,"font-family":"KaiTi, STKaiti, serif","font-size":str(size),"text-anchor":"middle"}).text=label
    x,y = origin = (121,159)
    junction = None
    for kind,label,dx,dy in elements:
        nx,ny = x + 75*float(dx), y - 36*float(dy)
        cx,cy = (x+nx)/2,(y+ny)/2
        angle = math.degrees(math.atan2(ny-y,nx-x))
        length = math.hypot(nx-x,ny-y)
        g = SubElement(layer,"g",{"transform":f"translate({cx} {cy}) rotate({angle})"})
        end = 19 if kind=="V" else 38 if kind=="R" else 5
        SubElement(g,"path",{"d":f"M {-length/2} 0 H {-end} M {end} 0 H {length/2}"})
        if kind=="V":
            SubElement(g,"circle",{"r":"19"})
            SubElement(layer,"path",{"d":f"M {cx-12} {cy} q 6 -14 12 0 t 12 0"})
            text(cx-58,cy+6,"输入 uᵢ")
        elif kind=="R":
            SubElement(g,"rect",{"x":"-38","y":"-9","width":"76","height":"18"})
            text(cx,cy-18,label)
            junction=(nx,ny)
        else:
            SubElement(g,"path",{"d":"M -5 -19 V 19 M 5 -19 V 19"})
            text(cx+38,cy+8,label)
        x,y=nx,ny
    line(x,y,*origin)
    jx,jy=junction
    line(jx,jy,466,jy)
    line(x,y,466,y)
    for yy in (jy,y):
        SubElement(layer,"circle",{"cx":str(jx),"cy":str(yy),"r":"3.5","fill":ink})
        SubElement(layer,"circle",{"cx":"471","cy":str(yy),"r":"4.5"})
    line(x,y,x,y+13)
    for k,w in enumerate((14,9,4)):
        line(x-w,y+13+5*k,x+w,y+13+5*k)
    text(530,(jy+y)/2+8,"输出 uₒ",accent)
    text(469,jy-11,"+",accent,18)
    text(469,y+23,"−",accent,18)
    text(x+44,y+28,"GND",ink,15)
    return tostring(svg,encoding="utf-8")
