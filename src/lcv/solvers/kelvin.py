"""开尔文采样几何判定（立项阶段三验收 5.2）。

电源板的 FB/反馈采样线必须从**负载端**取样，避开功率路径上的压降
（开尔文四线制思想）；若采样点靠近电源芯片端，反馈电压会包含功率走线
压降，导致稳压点偏移。本模块用几何判定识别非开尔文接法，并给出风险项与
修复建议；配故障注入以验证检出能力。

精度定位：几何趋势判定，非电路仿真。命名/电流识别为启发式，已披露。
"""

from __future__ import annotations

import math
from typing import Any

from ..graph.model import SemanticGraph, Track

# 采样网络命名启发式（FB/SENSE/REF 等反馈/采样线）
_SENSE_HINTS = ("FB", "SENSE", "ISENSE", "VSENSE", "REF", "FEEDBACK")
# 功率网络命名启发式
_POWER_HINTS = ("VOUT", "VCC", "VDD", "PWR", "OUT")


def _net_role(graph: SemanticGraph) -> tuple[set[str], set[str]]:
    """识别采样网络与功率网络（命名启发式 + meta 电流标注）。"""
    names = set(graph.net_names())
    sense = {n for n in names if any(h in n.upper() for h in _SENSE_HINTS)}
    power = {n for n in names if any(h in n.upper() for h in _POWER_HINTS)}
    # meta 里标注了大电流的网络也算功率网络
    for n, i in (graph.meta.get("current_by_net") or {}).items():
        if isinstance(i, (int, float)) and i >= 0.5:
            power.add(n)
    return sense, power - sense  # 采样/功率互斥


def _chip_positions(graph: SemanticGraph) -> list[tuple[float, float]]:
    return [(c.x, c.y) for c in graph.components]


def _endpoints(t: Track) -> list[tuple[float, float]]:
    return [(t.x1, t.y1), (t.x2, t.y2)]


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def kelvin_sense_check(graph: SemanticGraph) -> dict[str, Any]:
    """判定采样线是否从负载端取样（开尔文接法）。

    对每个采样网络：找功率网络的"负载远端"（离电源芯片最远的功率走线端点），
    若采样线所有端点都更靠近芯片而非负载远端 → 非开尔文风险（反馈含功率压降）。
    """
    sense, power = _net_role(graph)
    chips = _chip_positions(graph)
    risks: list[dict[str, Any]] = []
    checked = 0

    # 功率负载远端：离任一芯片最远的功率走线端点
    load_far: list[tuple[float, float]] = []
    pwr_tracks = [t for t in graph.tracks if t.net in power]
    for t in pwr_tracks:
        for ep in _endpoints(t):
            d_chip = min((_dist(ep, c) for c in chips), default=float("inf"))
            load_far.append((ep, d_chip))
    if not load_far or not chips:
        return {"sense_nets": sorted(sense), "power_nets": sorted(power),
                "checked": 0, "risks": [], "note": "无采样/功率网络或芯片位置，跳过"}

    # 取离芯片最远的那个端点作为负载远端
    far_point = max(load_far, key=lambda x: x[1])[0]

    for t in graph.tracks:
        if t.net not in sense:
            continue
        checked += 1
        eps = _endpoints(t)
        d_to_load = min(_dist(ep, far_point) for ep in eps)
        d_to_chip = min((min(_dist(ep, c) for c in chips) for ep in eps), default=float("inf"))
        if d_to_chip < d_to_load:  # 采样点更靠近源端 = 非开尔文
            risks.append({
                "kind": "non_kelvin_sense",
                "track_id": t.id,
                "net": t.net,
                "detail": f"采样线 {t.id} 端点距芯片 {d_to_chip:.0f}mil < 距负载远端 {d_to_load:.0f}mil；"
                          f"反馈将包含功率路径压降",
                "suggestion": f"把 {t.net} 采样点移到负载端/输出电容处（约 {far_point[0]:.0f},{far_point[1]:.0f}mil），"
                              f"与功率走线分离走线",
            })

    return {"sense_nets": sorted(sense), "power_nets": sorted(power),
            "checked": checked, "load_far_point": list(far_point),
            "risks": risks, "passed": not risks}


def inject_non_kelvin_fault(graph: SemanticGraph, sense_net: str = "FB") -> SemanticGraph:
    """故障注入：把采样线移到电源芯片附近，制造非开尔文接法（用于验证检出能力）。"""
    import copy
    g = copy.deepcopy(graph)
    chips = _chip_positions(g)
    if not chips:
        return g
    cx, cy = chips[0]
    for t in g.tracks:
        if t.net == sense_net:
            t.x1, t.y1 = cx + 100, cy + 100
            t.x2, t.y2 = cx + 400, cy + 100
    return g


def inject_kelvin_fix(graph: SemanticGraph, sense_net: str = "FB") -> SemanticGraph:
    """修复注入：把采样线移到负载远端附近（开尔文接法）。"""
    import copy
    g = copy.deepcopy(graph)
    rep = kelvin_sense_check(graph)
    if "load_far_point" not in rep:
        return g
    lx, ly = rep["load_far_point"]
    for t in g.tracks:
        if t.net == sense_net:
            t.x1, t.y1 = lx - 200, ly + 100
            t.x2, t.y2 = lx, ly + 100
    return g
