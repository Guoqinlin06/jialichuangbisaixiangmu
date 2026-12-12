"""把 11_export.js 的返回值拆成 lcv 语义图 / BOM / 网络-引脚映射三份报告。

用法：
    python projects/lv3_ams1117_psu/scripts/12_split_export.py \
        projects/lv3_ams1117_psu/reports/11_export.json \
        projects/lv3_ams1117_psu/reports
"""
import json
import sys
from pathlib import Path

src = Path(sys.argv[1])
out = Path(sys.argv[2])
raw = json.loads(src.read_text(encoding="utf-8"))
val = raw.get("value", raw)

graph = val["graph"]
bom = val["bom"]

(out / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "bom_raw.json").write_text(json.dumps(bom, ensure_ascii=False, indent=1), encoding="utf-8")

# 格式遵循 scripts/render_project.py 的约定：{"NET": [["REF", "PAD"], ...]}
net_pins = {}
for comp in graph.get("components", []):
    for pin in comp.get("pins", []):
        net = pin.get("net")
        if not net:
            continue
        net_pins.setdefault(net, []).append([comp["ref"], str(pin.get("number"))])
for k in net_pins:
    net_pins[k].sort()
(out / "net_pins.json").write_text(json.dumps(net_pins, ensure_ascii=False, indent=1), encoding="utf-8")

print(json.dumps({
    "components": len(graph.get("components", [])),
    "tracks": len(graph.get("tracks", [])),
    "vias": len(graph.get("vias", [])),
    "pours": len(graph.get("pours", [])),
    "nets": len(graph.get("nets", [])),
    "bom_rows": len(bom),
    "bom_missing_c": [b["ref"] for b in bom if not b.get("c")],
    "nets_pins": {k: len(v) for k, v in net_pins.items()},
}, ensure_ascii=False, indent=1))
