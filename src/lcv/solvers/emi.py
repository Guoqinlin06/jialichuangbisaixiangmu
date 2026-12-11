"""EMI 辐射点估算（补齐立项 5.1"计算热点与辐射点"的字面缺口）。

物理模型（简化小环天线远场，趋势估算，非全波仿真）：
  信号跨参考平面分割 → 回流绕行 → 形成环路
  环路面积 A = 缺口长度 × 回流绕行距离（到最近回流过孔）
  小环远场 E ≈ (μ0 · f² · I · A) / (2π · r · c)   [V/m]
  其中 μ0=4πe-7 H/m，c=3e8 m/s，f=频率，I=电流，A=环路面积，r=观测距离

局限如实披露：
  - 忽略共模、介质损耗、邻近效应、真实回流路径分布；
  - 观测点固定 3m（EMC 常规距离），频率/电流由调用方给定；
  - 结果用于定位"哪个跨分割点最可能辐射"，对标 EMC 暗室实测需校准。
"""

from __future__ import annotations

import math
from typing import Any

from ..graph.model import SemanticGraph
from .returnpath import scan_return_path

MU0 = 4.0 * math.pi * 1e-7  # H/m
C0 = 3.0e8                   # m/s
MIL_PER_M = 39_370.07874


def _loop_area_m2(split: dict[str, Any]) -> float:
    """环路面积 = 缺口长度 × 到最近回流过孔距离（mil² → m²）。"""
    length_mil = float(split.get("length_mil") or 0)
    dist_mil = float(split.get("return_via_distance_mil") or 0)
    if not split.get("nearest_return_via") or dist_mil <= 0:
        # 无回流过孔：按缺口长度自身形成细长环路，保守取长度的 10% 为宽度
        dist_mil = length_mil * 0.1
    return (length_mil / MIL_PER_M) * (dist_mil / MIL_PER_M)


def radiated_field_v_per_m(area_m2: float, freq_hz: float, current_a: float,
                           distance_m: float = 3.0) -> float:
    """小环远场电场强度估算（V/m）。"""
    if area_m2 <= 0 or freq_hz <= 0 or current_a <= 0 or distance_m <= 0:
        return 0.0
    # 标准小环远场：E = η0 · β² · I · A / (4πr)，η0=√(μ0/ε0)=120π Ω，β=2πf/c
    # 展开 = 120π² · f² · I · A / (c² · r)
    # 2026-12-11 修正：旧式 μ0·f²·I·A/(2πrc) 系数小约 20 倍（26dB），
    # 会严重低估场强导致 EMI 超限漏报。经标准公式独立核对后改正。
    eta0 = 120.0 * math.pi
    beta = 2 * math.pi * freq_hz / C0
    return eta0 * beta * beta * current_a * area_m2 / (4 * math.pi * distance_m)


def emi_report(graph: SemanticGraph, *, freq_hz: float = 8.0e8,
               current_a: float = 0.05, distance_m: float = 3.0,
               limit_dbuv_m: float = 40.0) -> dict[str, Any]:
    """计算 EMI 辐射点清单，按场强降序，标注超限项。"""
    rp = scan_return_path(graph)
    points = []
    # 源 1：跨分割回流环路（已有回流扫描结果）
    for s in rp["splits"]:
        area = _loop_area_m2(s)
        e = radiated_field_v_per_m(area, freq_hz, current_a, distance_m)
        dbuv = 20 * math.log10(max(e, 1e-12)) + 120  # V/m → dBµV/m
        points.append({
            "net": s["net"],
            "track_id": s["track_id"],
            "location_mil": s["split_start"],
            "loop_length_mil": round(float(s["length_mil"]), 2),
            "return_distance_mil": round(float(s.get("return_via_distance_mil") or 0), 2),
            "loop_area_mm2": round(area * 1e6, 4),
            "field_v_per_m": round(e, 8),
            "field_dbuv_m": round(dbuv, 2),
            "over_limit": dbuv > limit_dbuv_m,
            "source": "return_path_split",
        })
    # 源 2：高 dv/dt 开关节点（电源板典型辐射源）——走线自身构成细长环路
    # 识别 SW / SWITCH / PHASE 等网络，或调用方指定的开关网络
    sw_tracks = [t for t in graph.tracks
                 if any(k in t.net.upper() for k in ("SW", "PHASE", "BOOT", "LX"))]
    for t in sw_tracks:
        length_mil = t.length()
        # 细长环路：宽度取走线宽的 3 倍（回流在相邻平面，近似）
        width_mil = t.width * 3
        area = (length_mil / MIL_PER_M) * (width_mil / MIL_PER_M)
        e = radiated_field_v_per_m(area, freq_hz, current_a, distance_m)
        dbuv = 20 * math.log10(max(e, 1e-12)) + 120
        points.append({
            "net": t.net,
            "track_id": t.id,
            "location_mil": [t.x1, t.y1],
            "loop_length_mil": round(length_mil, 2),
            "return_distance_mil": round(width_mil, 2),
            "loop_area_mm2": round(area * 1e6, 4),
            "field_v_per_m": round(e, 8),
            "field_dbuv_m": round(dbuv, 2),
            "over_limit": dbuv > limit_dbuv_m,
            "source": "switching_node",
        })
    points.sort(key=lambda x: -x["field_dbuv_m"])
    top = points[0] if points else None
    return {
        "method": "small-loop far-field approximation (trend only; disclose vs EMC chamber)",
        "assumptions": {
            "frequency_hz": freq_hz, "current_a": current_a,
            "observation_distance_m": distance_m, "limit_dbuv_m": limit_dbuv_m,
        },
        "return_split_count": rp["summary"]["split_count"],
        "radiator_count": len(points),
        "worst_radiator": top,
        "radiators": points[:20],
        "over_limit_count": sum(1 for p in points if p["over_limit"]),
        "hotspot": {
            "net": top["net"] if top else None,
            "location_mil": top["location_mil"] if top else None,
            "basis": "largest loop area × field strength",
        },
    }
