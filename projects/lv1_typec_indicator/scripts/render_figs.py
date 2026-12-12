"""用 lcv.render 把 Lv.1 语义图渲染成原理图/PCB SVG。"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from lcv.render import render_schematic, render_pcb

base = Path(__file__).resolve().parents[1]
rep = base / "reports"
g = json.load(open(rep / "graph.json", encoding="utf-8"))
schpins = json.load(open(rep / "27_schpins.json", encoding="utf-8"))["value"]

# 网络→引脚(用已知设计，来自05_nets.js)
net_pins = {
 "GND":[("J1","B1A12"),("J1","A1B12"),("R1","2"),("R2","2"),("D1","1")],
 "VBUS_IN":[("J1","A4B9"),("J1","B4A9"),("F1","1")],
 "5V":[("F1","2"),("R3","1")],
 "CC1":[("J1","A5"),("R1","1")],
 "CC2":[("J1","B5"),("R2","1")],
 "LED_A":[("D1","2"),("R3","2")],
}
# 引脚坐标映射 {ref:{num:(x,y)}}
pinmap={}
for c in schpins:
    pinmap[c["ref"]]={str(p["num"]):(p["x"],p["y"]) for p in c["pins"]}
# 组件坐标（用原理图引脚中心近似）
for c in g["components"]:
    ref=c["ref"]
    if ref in pinmap and pinmap[ref]:
        xs=[v[0] for v in pinmap[ref].values()]; ys=[v[1] for v in pinmap[ref].values()]
        c["x"]=sum(xs)/len(xs); c["y"]=sum(ys)/len(ys)
g2=dict(g); g2["nets"]=[{"name":n,"pins":ps} for n,ps in net_pins.items()]
svg_sch = render_schematic(g2, pinmap, "Lv.1 Type-C 供电指示灯 · 原理图")
(rep / "schematic.svg").write_text(svg_sch, encoding="utf-8")
svg_pcb = render_pcb(g, "Lv.1 Type-C 供电指示灯 · PCB (20×15mm 2层)")
(rep / "pcb.svg").write_text(svg_pcb, encoding="utf-8")
print("生成:", rep/"schematic.svg", len(svg_sch))
print("生成:", rep/"pcb.svg", len(svg_pcb))
