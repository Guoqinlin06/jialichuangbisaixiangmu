"""飞针测试点文件解析与位号级制造核验。

FlyingProbeTesting.json（嘉立创 EDA 导出，实测结构）：
{
  "lengthUnit": "mil",
  "components": {"fields": [...], "rows": [[idx, "C1", "T", x, y, angle], ...]},
  "pins": {"fields": ["PIN_NO","PIN_NAME","PIN_X","PIN_Y","LAYER","PIN_TYPE",
                      "NET_NAME",...,"PAD_ANGLE"], "rows": [...]}
}

这是制造包的"位号-引脚-网络-坐标"真实映射，可替代 Gerber 几何重建的
语义缺失，实现与原理图网表的位号级精确比对（升级清单 P1）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def parse_flying_probe(path: str | Path) -> dict[str, Any]:
    """解析飞针测试点文件 → {pins, components, networks}。"""
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return parse_flying_probe_dict(data, source=str(p))


def parse_flying_probe_dict(data: dict[str, Any], *, source: str = "") -> dict[str, Any]:
    unit = str(data.get("lengthUnit", "mil"))
    scale = 1.0 if unit.lower() == "mil" else 39.3701  # 若为 mm 则转 mil

    comp_fields = data.get("components", {}).get("fields", [])
    comp_rows = data.get("components", {}).get("rows", [])
    pin_fields = data.get("pins", {}).get("fields", [])
    pin_rows = data.get("pins", {}).get("rows", [])

    def idx(fields: list[str], name: str) -> int:
        return fields.index(name) if name in fields else -1

    ci = {n: idx(comp_fields, n) for n in
          ("COMPONENT_NO", "COMPONENT_NAME", "LAYER", "X_COORDINATE", "Y_COORDINATE", "ANGLE")}
    pi = {n: idx(pin_fields, n) for n in
          ("PIN_NO", "PIN_NAME", "PIN_X", "PIN_Y", "LAYER", "PIN_TYPE",
           "NET_NAME", "PAD_ANGLE")}

    components: dict[str, Any] = {}
    for row in comp_rows:
        if ci["COMPONENT_NAME"] < 0 or ci["COMPONENT_NAME"] >= len(row):
            continue
        ref = str(row[ci["COMPONENT_NAME"]])
        components[ref] = {
            "layer": row[ci["LAYER"]] if ci["LAYER"] >= 0 else "",
            "x": float(row[ci["X_COORDINATE"]]) * scale if ci["X_COORDINATE"] >= 0 else 0.0,
            "y": float(row[ci["Y_COORDINATE"]]) * scale if ci["Y_COORDINATE"] >= 0 else 0.0,
            "angle": float(row[ci["ANGLE"]]) if ci["ANGLE"] >= 0 else 0.0,
        }

    pins: list[dict[str, Any]] = []
    networks: dict[str, list[str]] = {}
    for row in pin_rows:
        if pi["PIN_NAME"] < 0 or pi["PIN_NAME"] >= len(row):
            continue
        name = str(row[pi["PIN_NAME"]])
        net = str(row[pi["NET_NAME"]]) if pi["NET_NAME"] >= 0 and pi["NET_NAME"] < len(row) else ""
        angle = float(row[pi["PAD_ANGLE"]]) if pi["PAD_ANGLE"] >= 0 and pi["PAD_ANGLE"] < len(row) else 0.0
        pin = {
            "name": name,
            "ref_pin": name,  # 形如 "C1_1"
            "net": net,
            "x": float(row[pi["PIN_X"]]) * scale if pi["PIN_X"] >= 0 else 0.0,
            "y": float(row[pi["PIN_Y"]]) * scale if pi["PIN_Y"] >= 0 else 0.0,
            "angle": angle,
        }
        pins.append(pin)
        # C1_1 → C1.1（与原理图网表格式对齐）
        key = name.replace("_", ".", 1)
        if net:
            networks.setdefault(net, []).append(key)

    return {
        "source": source, "unit": unit,
        "components": components, "pins": pins,
        "networks": {k: sorted(v) for k, v in networks.items()},
        "stats": {"component_count": len(components), "pin_count": len(pins),
                  "network_count": len(networks)},
    }


def compare_flying_probe_to_schematic(fp: dict[str, Any], sch: dict[str, Any]) -> dict[str, Any]:
    """飞针测试点（制造包）vs 原理图网表：位号.引脚 级精确比对。"""
    fnets = {k: set(v) for k, v in fp.get("networks", {}).items()}
    snets = {k: set(v) for k, v in sch.get("networks", {}).items()}
    # 建立 引脚→网络 映射，不依赖网络名（制造包网络名可能是 NET_1）
    fp_map = {pin: net for net, pins in fnets.items() for pin in pins}
    sc_map = {pin: net for net, pins in snets.items() for pin in pins}
    all_pins = set(fp_map) | set(sc_map)
    missing_in_fp = sorted(set(sc_map) - set(fp_map))
    missing_in_sch = sorted(set(fp_map) - set(sc_map))
    wrong_net = []
    for pin in sorted(set(fp_map) & set(sc_map)):
        # 以原理图网络名为基准，比较"同一网络成员集合"是否一致
        if fp_map[pin] != sc_map[pin]:
            # 网络名不同不算错（命名可不同），用成员集合等价判断
            fp_peer = fnets[fp_map[pin]]
            sc_peer = snets[sc_map[pin]]
            if fp_peer != sc_peer:
                wrong_net.append({"pin": pin, "fp_net": fp_map[pin], "sc_net": sc_map[pin]})
    # 制造包额外网络（原理图未连接）：多为机械孔/未用焊盘/测试点，属预期差异，单独披露
    extra_fp_nets = sorted(set(fnets) - set(snets))
    return {
        "pin_count_fp": len(fp_map), "pin_count_schematic": len(sc_map),
        "missing_in_fabrication": missing_in_fp[:20],
        "missing_in_fabrication_total": len(missing_in_fp),
        "missing_in_schematic": missing_in_sch[:20],
        "missing_in_schematic_total": len(missing_in_sch),
        "extra_pins_in_fabrication": missing_in_sch[:30],
        # 列表截断展示，但总数必须如实给出（否则评审以为差异只有截断后的数量）
        "extra_pins_in_fabrication_total": len(missing_in_sch),
        "extra_networks_in_fabrication": extra_fp_nets[:30],
        "extra_networks_in_fabrication_total": len(extra_fp_nets),
        "wrong_net_members": wrong_net[:20],
        "wrong_net_members_total": len(wrong_net),
        # 判等价只看"原理图引脚是否齐全 + 网络成员是否一致"；
        # 制造包额外引脚作为披露项，不判为制造错误
        "equivalent": not missing_in_fp and not wrong_net,
        "method": "pin-level set equivalence (schematic pins must exist in fabrication; extra fp pins disclosed)",
    }


def detect_rotation_errors(fp: dict[str, Any], sch: dict[str, Any]) -> list[dict[str, Any]]:
    """贴片旋转偏置检测：制造包器件角度 vs 原理图预期角度（默认 0）。

    真实场景：PnP 文件给出贴装角；这里用飞针文件的 COMPONENT ANGLE 近似。
    """
    out = []
    for ref, c in fp.get("components", {}).items():
        angle = float(c.get("angle", 0)) % 360
        # 非零且非 180 的贴装角通常表示旋转偏置（180 常用于反面器件，宽限）
        if angle not in (0.0, 180.0):
            out.append({"ref": ref, "angle": angle, "expected": 0,
                        "kind": "rotation_offset"})
    return out
