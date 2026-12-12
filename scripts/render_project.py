"""通用渲染：项目目录 → 原理图/PCB SVG（复用 lcv.render）。

用法: PYTHONPATH=src python scripts/render_project.py projects/lvX_xxx \
      --net-pins '{"NET":[["REF","PAD"],...],...}'
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from lcv.render import render_pcb, render_schematic  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("project", help="项目目录")
    ap.add_argument("--net-pins", help="网络-引脚映射 JSON 文件（可选）")
    args = ap.parse_args()
    proj = Path(args.project)
    rep = proj / "reports"
    graph = json.load(open(rep / "graph.json", encoding="utf-8"))
    pinmap: dict = {}
    pins_file = rep / "04_pins.json"
    if pins_file.exists():
        raw = json.load(open(pins_file, encoding="utf-8"))
        data = raw.get("value", raw)
        for c in data:
            ref = c.get("designator", "?")
            pinmap[ref] = {str(p["num"]): (p["x"], p["y"]) for p in c.get("pins", [])}
    # 组件坐标用引脚中心
    for c in graph.get("components", []):
        ref = c["ref"]
        if pinmap.get(ref):
            xs = [v[0] for v in pinmap[ref].values()]
            ys = [v[1] for v in pinmap[ref].values()]
            c["x"], c["y"] = sum(xs)/len(xs), sum(ys)/len(ys)
    g2 = dict(graph)
    if args.net_pins:
        nets = json.load(open(args.net_pins, encoding="utf-8"))
        g2["nets"] = [{"name": n, "pins": ps} for n, ps in nets.items()]
    sch = render_schematic(g2, pinmap or None, graph.get("name", "project") + " · 原理图")
    pcb = render_pcb(graph, graph.get("name", "project") + " · PCB")
    (rep / "schematic.svg").write_text(sch, encoding="utf-8")
    (rep / "pcb.svg").write_text(pcb, encoding="utf-8")
    print(f"生成 {rep/'schematic.svg'} ({len(sch)} chars)")
    print(f"生成 {rep/'pcb.svg'} ({len(pcb)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
