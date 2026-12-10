"""钢网（Paste Mask）解析与开口检查（补齐验收 7.1 字面缺口）。

验收 7.1 原文："制造包反向提取（Gerber/钻孔/钢网/坐标/BOM）"。
此前解析了 Gerber/钻孔/坐标(飞针)/BOM，唯独漏了钢网。

嘉立创 EDA 导出：Gerber_TopPasteMaskLayer.GTP / Gerber_BottomPasteMaskLayer.GBP。
钢网层描述的是锡膏印刷开口，开口面积 / 焊盘面积 = 面积比（area ratio），
SPI（锡膏检查）经验阈值：面积比 < 0.66 或宽深比 < 1.5 时印刷可靠性下降。

本模块：
  - 解析钢网 flash（矩形/圆形开口）→ 位置、尺寸、面积
  - 与支持层（铜层焊盘）坐标对照，计算开口/焊盘面积比
  - 标记小开口（少锡风险）与大开口（桥连风险）
  - 纯几何近似，如实披露（真实 SPI 需 3D 锡膏体积）
"""

from __future__ import annotations

import math
from typing import Any

from .gerber import GerberLayer

# SPI 经验阈值（IPC-7525 面积比宽限）
MIN_AREA_RATIO = 0.66
MAX_AREA_RATIO = 1.10  # 开口大于焊盘过多 → 桥连/锡珠风险


def parse_stencil_openings(layer: GerberLayer, *, unit_scale: float = 1.0) -> dict[str, Any]:
    """从钢网层提取开口清单。坐标统一为 mil（Gerber 解析已是 mil）。"""
    openings = []
    for i, f in enumerate(layer.flashes):
        d = float(f.diameter or 0) * unit_scale
        area = math.pi * (d / 2) ** 2  # 圆形 aperture 近似
        openings.append({
            "id": f"{layer.name}:{i}",
            "x": round(f.x, 3), "y": round(f.y, 3),
            "diameter_mil": round(d, 3),
            "area_mil2": round(area, 3),
            "aperture": f.aperture,
        })
    # draw 多为开口轮廓线或绘图轨迹，不等于独立开口：只统计，不混入开口清单
    # （实测顶层 807 条 draw 若算作开口会产生 246 个误配对）
    contour_segments = sum(1 for d in layer.draws
                           if math.hypot(d.x2 - d.x1, d.y2 - d.y1) >= 1)
    return {
        "layer": layer.name,
        "opening_count": len(openings),
        "total_open_area_mil2": round(sum(o["area_mil2"] for o in openings), 3),
        "contour_segments": contour_segments,
        "openings": openings,
    }


def stencil_vs_pads(stencil: dict[str, Any], copper_layer: GerberLayer,
                    *, tol_mil: float = 5.0) -> dict[str, Any]:
    """钢网开口 vs 铜层焊盘：按坐标配对，计算面积比。"""
    pads = [{"x": f.x, "y": f.y, "area": math.pi * (float(f.diameter or 0) / 2) ** 2}
            for f in copper_layer.flashes]
    ratios = []
    unmatched = []
    for o in stencil["openings"]:
        hit = next((p for p in pads
                    if abs(p["x"] - o["x"]) <= tol_mil and abs(p["y"] - o["y"]) <= tol_mil), None)
        if not hit or hit["area"] <= 0:
            unmatched.append(o["id"])
            continue
        ratio = o["area_mil2"] / hit["area"]
        ratios.append({
            "opening": o["id"], "ratio": round(ratio, 3),
            "risk": "insufficient_paste" if ratio < MIN_AREA_RATIO else
                    ("excess_paste" if ratio > MAX_AREA_RATIO else "ok"),
        })
    risky = [r for r in ratios if r["risk"] != "ok"]
    return {
        "matched_count": len(ratios),
        "unmatched_count": len(unmatched),
        "min_ratio": round(min((r["ratio"] for r in ratios), default=0), 3),
        "max_ratio": round(max((r["ratio"] for r in ratios), default=0), 3),
        "risky_openings": risky[:30],
        "risky_count": len(risky),
        "unmatched_sample": unmatched[:10],
        "thresholds": {"min_area_ratio": MIN_AREA_RATIO, "max_area_ratio": MAX_AREA_RATIO},
    }


def stencil_report(stencil_layers: list[GerberLayer], copper_layers: list[GerberLayer],
                   ) -> dict[str, Any]:
    """完整钢网报告：逐层开口 + 与铜层配对。"""
    out = []
    for s in stencil_layers:
        op = parse_stencil_openings(s)
        # 顶层钢网配顶层铜，底层配底层铜
        side = "top" if "Top" in s.name or s.name.endswith("GTP") else "bottom"
        cu = next((c for c in copper_layers
                   if ("Top" in c.name and side == "top") or
                      ("Bottom" in c.name and side == "bottom")), None)
        entry = {"layer": s.name, "side": side,
                 "opening_count": op["opening_count"],
                 "contour_segments": op["contour_segments"],
                 "total_open_area_mil2": op["total_open_area_mil2"]}
        if cu:
            entry["pad_match"] = stencil_vs_pads(op, cu)
        else:
            entry["pad_match"] = {"error": "no matching copper layer"}
        out.append(entry)
    return {
        "method": "paste-mask flash/draw geometry + area-ratio vs copper pad (SPI trend)",
        "layers": out,
        "total_openings": sum(x["opening_count"] for x in out),
        "caveat": "2D area approximation; real SPI requires 3D solder paste volume",
    }
