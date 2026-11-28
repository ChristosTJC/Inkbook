"""Fetch the pinned, redistributable WenKai webfont for a source-only checkout."""
from pathlib import Path
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor
import json

ROOT=Path(__file__).resolve().parents[1]
BASE="https://raw.githubusercontent.com/Prism-Shadow/penguin-harness/32b5ebb83404afe07b27bd60147f741988b95418/packages/ui/src/"
TARGET=ROOT/"web"/"vendor"/"wenkai"
SLICES={"0.woff2":57512,"1.woff2":17004,"10.woff2":62328,"11.woff2":63200,"12.woff2":62240,"13.woff2":62524,"14.woff2":62928,"15.woff2":62456,"16.woff2":62224,"166.woff2":57152,"17.woff2":62004,"18.woff2":61592,"19.woff2":63200,"2.woff2":27860,"20.woff2":62664,"21.woff2":61304,"22.woff2":61208,"23.woff2":62048,"24.woff2":62244,"25.woff2":46372,"253.woff2":42928,"256.woff2":61736,"257.woff2":63704,"258.woff2":14080,"26.woff2":66788,"27.woff2":67628,"28.woff2":65716,"29.woff2":66136,"3.woff2":66176,"30.woff2":66092,"31.woff2":64948,"32.woff2":63604,"33.woff2":64520,"34.woff2":63444,"35.woff2":62352,"36.woff2":63036,"37.woff2":63084,"38.woff2":63124,"39.woff2":4736,"4.woff2":64596,"5.woff2":64428,"59.woff2":24260,"6.woff2":64160,"7.woff2":62740,"71.woff2":56212,"73.woff2":59232,"8.woff2":62348,"9.woff2":63760}

def fetch_one(item):
    name,size=item
    dest=TARGET/"fonts"/name
    if dest.is_file() and dest.stat().st_size==size:
        return
    with urlopen(BASE+"themes/doodle/fonts/"+name,timeout=30) as resp:
        raw=resp.read()
    if len(raw)!=size or raw[:4]!=b"wOF2":
        raise ValueError(name)
    dest.write_bytes(raw)

if __name__=="__main__":
    (TARGET/"fonts").mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch_one,SLICES.items()))
    css=urlopen(BASE+"themes/doodle/fonts.css",timeout=30).read()
    (TARGET/"faces.css").write_bytes(css)
    (ROOT/"licenses").mkdir(exist_ok=True)
    (ROOT/"licenses"/"LXGW-OFL.txt").write_bytes(urlopen(BASE+"fonts/LICENSES/lxgw-wenkai-gb-screen.txt",timeout=30).read())
