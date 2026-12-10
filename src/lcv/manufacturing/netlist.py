"""原理图网表解析（真实基准）：嘉立创 EDA .enet 格式。

结构（实测 music-player/outputs/网表.enet）：
{
  "components": {
    "<uid>": {
      "props": {"Designator": "C1", "Value": "100nF", ...},
      "pinInfoMap": {"1": {"number": "1", "net": "GND", ...}, ...},
      "footprintAttrKeys": [...]
    }, ...
  }, ...
}

输出基准：{ "networks": {net: ["C1.1", "U2.3", ...]}, "components": {...} }
用于制造包反向核验的"重建网表 vs 原理图网表"真实比对。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def parse_schematic_netlist(path: str | Path) -> dict[str, Any]:
    """解析 .enet → 基准网表（位号.引脚 → 网络）。"""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return netlist_from_dict(data, source=str(p))


def netlist_from_dict(data: dict[str, Any], *, source: str = "") -> dict[str, Any]:
    comps = data.get("components") or {}
    networks: dict[str, list[str]] = {}
    components: dict[str, Any] = {}
    for uid, obj in comps.items():
        props = obj.get("props") or {}
        ref = str(props.get("Designator", uid))
        components[ref] = {
            "value": props.get("Value", ""),
            "footprint": props.get("FootprintName", props.get("Footprint", "")),
        }
        for pin in (obj.get("pinInfoMap") or {}).values():
            net = pin.get("net")
            if net is None or str(net).strip() == "":
                continue  # 未连接的引脚不进网表
            num = str(pin.get("number", ""))
            networks.setdefault(str(net), []).append(f"{ref}.{num}")

    # 规范化：排序、去重
    networks = {n: sorted(set(pins)) for n, pins in networks.items()}
    return {
        "source": source,
        "networks": networks,
        "components": components,
        "stats": {
            "network_count": len(networks),
            "component_count": len(components),
            "connection_count": sum(len(v) for v in networks.values()),
        },
    }


def compare_rebuilt_to_schematic(rebuilt: dict[str, Any], schematic: dict[str, Any]) -> dict[str, Any]:
    """Gerber 重建网表 vs 原理图网表比对。

     Gerber 重建用几何连通分量（NET_000...），无位号语义；因此比对分两层：
     1. 拓扑层：网络数量、连接点数量分布（几何焊盘数 vs 原理图引脚数）
     2. 语义层：若重建能提供位号（来自 PnP 坐标文件），做位号级精确比对

     本实现的诚实定位：拓扑层比对 + 明确披露语义层限制。
    """
    rb = rebuilt.get("networks", {})
    sc = schematic.get("networks", {})
    rb_nets = len(rb)
    sc_nets = len(sc)
    rb_conns = sum(len(v) for v in rb.values())
    sc_conns = sum(len(v) for v in sc.values())
    delta_nets = rb_nets - sc_nets
    delta_conns = rb_conns - sc_conns
    # 网络规模分布（拓扑指纹）：按连接点数分桶
    def histogram(nets):
        from collections import Counter
        return dict(sorted(Counter(len(v) for v in nets.values()).items()))
    rb_hist, sc_hist = histogram(rb), histogram(sc)
    return {
        "topology": {
            "rebuilt_network_count": rb_nets,
            "schematic_network_count": sc_nets,
            "delta_network_count": delta_nets,
            "rebuilt_connection_count": rb_conns,
            "schematic_connection_count": sc_conns,
            "delta_connection_count": delta_conns,
            "rebuilt_size_histogram": rb_hist,
            "schematic_size_histogram": sc_hist,
        },
        "semantic_level": {
            "available": False,
            "reason": "Gerber 几何重建无位号语义；需 PnP 坐标文件提供位号-位置映射后才能做位号级精确比对",
        },
        "equivalent": delta_nets == 0 and rb_hist == sc_hist,
        "method": "topology fingerprint comparison (disclose semantic limitation)",
    }
