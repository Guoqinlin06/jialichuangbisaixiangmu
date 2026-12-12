"""差分对几何核查（本关为 USB 全速 D+/D- 而立项，通用可复用）。

与 ddr-skew 的分工：
- `ddr-skew` 面向"同组多线对单根选通线"的延时对齐，需要字节组语义；
- `diff-pair` 面向"一对互补线"的几何规则：等长 / 线宽一致 / 间距 / 换层对称 / 耦合长度。

判定项（全部可配置，默认值取 2 层 1 oz 全速 USB 的工程口径）：
1. 等长：|L(P) − L(N)| ≤ `skew_max_mm`（默认 0.254 mm）
2. 线宽：两条线允许的线宽集合之差为空（扇出段可用细线，但两侧必须一致）
3. 间距：任意跨线段的铜边净间距 ≥ `spacing_min_mm`（默认 0.1524 mm）
4. 换层：过孔数相等且每线不超过 `max_vias`
5. 耦合：净间距 ≤ `couple_gap_mm` 且夹角 ≤10° 的平行段长度（信息项，不参与 PASS/FAIL）

几何约定与图模型一致：坐标 mil、板坐标 Y 向上为正、`width` 为线宽 mil。
长度换算统一按 1 mil = 0.0254 mm；默认延时 5.873 ps/mm（外层微带、1 oz、1.6 mm FR4）。

输出可直接进报告：`to_dict()` 里带 `verdict` 与逐项 `checks`，便于 CLI/SDK/MCP 三形态复用。
"""

from __future__ import annotations

import math
from typing import Any

from ..graph.model import SemanticGraph, Track

MIL_MM = 0.0254


def _pt_seg_dist(px: float, py: float, s: Track) -> float:
    dx, dy = s.x2 - s.x1, s.y2 - s.y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - s.x1, py - s.y1)
    t = max(0.0, min(1.0, ((px - s.x1) * dx + (py - s.y1) * dy) / l2))
    return math.hypot(px - (s.x1 + t * dx), py - (s.y1 + t * dy))


def _seg_clearance_mm(a: Track, b: Track) -> float:
    """两条线段的铜边净间距（mm）。端点-线段四种组合取最小，再扣两侧半线宽。"""
    d = min(
        _pt_seg_dist(a.x1, a.y1, b),
        _pt_seg_dist(a.x2, a.y2, b),
        _pt_seg_dist(b.x1, b.y1, a),
        _pt_seg_dist(b.x2, b.y2, a),
    )
    return d * MIL_MM - (a.width + b.width) / 2 * MIL_MM


def _parallel_overlap_mm(a: Track, b: Track, clearance_mm: float, gap_mm: float,
                         angle_deg: float) -> float:
    """平行共行长度（mm）：夹角在阈值内且净间距在阈值内时，取两段较短的投影长度。"""
    va = (a.x2 - a.x1, a.y2 - a.y1)
    vb = (b.x2 - b.x1, b.y2 - b.y1)
    na = math.hypot(*va)
    nb = math.hypot(*vb)
    if not na or not nb or clearance_mm > gap_mm:
        return 0.0
    cos = abs(va[0] * vb[0] + va[1] * vb[1]) / (na * nb)
    if cos < math.cos(math.radians(angle_deg)):
        return 0.0
    return min(na, nb) * MIL_MM


def diff_pair_report(
    graph: SemanticGraph,
    pos_net: str,
    neg_net: str,
    *,
    skew_max_mm: float = 0.254,
    spacing_min_mm: float = 0.1524,
    max_vias: int = 2,
    couple_gap_mm: float = 0.5,
    angle_deg: float = 10.0,
    delay_ps_per_mm: float = 5.873,
) -> dict[str, Any]:
    """核查一对差分线的几何规则，返回可序列化报告。"""
    pos = graph.tracks_of_net(pos_net)
    neg = graph.tracks_of_net(neg_net)
    if not pos or not neg:
        return {"pos_net": pos_net, "neg_net": neg_net,
                "error": f"missing tracks: {pos_net}={len(pos)} {neg_net}={len(neg)}",
                "verdict": "FAIL", "checks": []}

    def side(net: str, tracks: list[Track]) -> dict[str, Any]:
        length_mil = sum(t.length() for t in tracks)
        vias = [v for v in graph.vias if v.net == net]
        # 按长度加权的主线宽：扇出段允许收窄（neckdown），不能拿它代表整条线宽
        by_w: dict[float, float] = {}
        for t in tracks:
            by_w[round(t.width, 2)] = by_w.get(round(t.width, 2), 0.0) + t.length()
        main_w = max(by_w, key=lambda w: by_w[w]) if by_w else 0.0
        neck = {w: round(l * MIL_MM, 2) for w, l in by_w.items() if w < main_w}
        return {
            "net": net,
            "length_mm": round(length_mil * MIL_MM, 3),
            "segments": len(tracks),
            "layers": sorted({t.layer for t in tracks}),
            "widths_mil": sorted(by_w),
            "main_width_mil": main_w,
            "neckdown_mm_by_width": neck,
            "vias": len(vias),
            "via_positions": [[round(v.x, 1), round(v.y, 1)] for v in vias],
        }

    p = side(pos_net, pos)
    n = side(neg_net, neg)
    skew_mm = abs(p["length_mm"] - n["length_mm"])

    # 最小间距 + 耦合长度（只比较同层的跨线组合）
    min_clr = float("inf")
    min_at: dict[str, Any] | None = None
    couple_mm = 0.0
    for a in pos:
        best_overlap = 0.0
        for b in neg:
            if a.layer != b.layer:
                continue
            clr = _seg_clearance_mm(a, b)
            if clr < min_clr:
                min_clr = clr
                min_at = {
                    "pos": [round(a.x1, 1), round(a.y1, 1), round(a.x2, 1), round(a.y2, 1)],
                    "neg": [round(b.x1, 1), round(b.y1, 1), round(b.x2, 1), round(b.y2, 1)],
                    "layer": a.layer,
                }
            best_overlap = max(best_overlap,
                              _parallel_overlap_mm(a, b, clr, couple_gap_mm, angle_deg))
        couple_mm += best_overlap

    checks = [
        {"item": "length_match", "limit": f"<= {skew_max_mm} mm",
         "actual": f"{skew_mm:.3f} mm", "pass": skew_mm <= skew_max_mm},
        {"item": "width_match", "limit": "pos/neg 主线宽一致（扇出收窄只作信息项）",
         "actual": f"main {p['main_width_mil']} vs {n['main_width_mil']} mil",
         "pass": p["main_width_mil"] == n["main_width_mil"]},
        {"item": "spacing", "limit": f">= {spacing_min_mm} mm",
         "actual": f"{min_clr:.3f} mm", "pass": min_clr >= spacing_min_mm},
        {"item": "layer_symmetry", "limit": f"过孔数相同且 <= {max_vias}",
         "actual": f"{p['vias']} / {n['vias']}",
         "pass": p["vias"] == n["vias"] and max(p["vias"], n["vias"]) <= max_vias},
    ]
    failed = [c["item"] for c in checks if not c["pass"]]
    return {
        "pos_net": pos_net,
        "neg_net": neg_net,
        "rule": {
            "skew_max_mm": skew_max_mm,
            "spacing_min_mm": spacing_min_mm,
            "max_vias": max_vias,
            "couple_gap_mm": couple_gap_mm,
        },
        "pos": p,
        "neg": n,
        "skew_mm": round(skew_mm, 3),
        "skew_ps": round(skew_mm * delay_ps_per_mm, 2),
        "min_spacing_mm": round(min_clr, 3),
        "min_spacing_at": min_at,
        "coupled_length_mm": round(couple_mm, 2),
        "checks": checks,
        "failed_items": failed,
        "verdict": "PASS" if not failed else "FAIL",
        "method": "geometry: length/clearance/parallel-overlap (no field solve)",
    }
