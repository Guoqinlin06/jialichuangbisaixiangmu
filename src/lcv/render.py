"""语义图 → 原理图/PCB 可视化（SVG）。

给 lcv 新增的绘图能力：把 EDA 导出的语义图（components/nets/tracks/outline）
渲染成可读的 SVG，用于报告、文档与演示。纯标准库，无第三方依赖。
"""

from __future__ import annotations

from html import escape
from typing import Any


def _svg_open(w: int, h: int, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" font-family="Consolas,Menlo,monospace">'
            f'<title>{escape(title)}</title>'
            f'<rect width="100%" height="100%" fill="#0d1117"/>'
            f'<text x="16" y="28" fill="#e6edf3" font-size="18" font-weight="bold">{escape(title)}</text>')


def _net_color(net: str) -> str:
    palette = ["#58a6ff", "#3fb950", "#d29922", "#f778ba", "#a371f7", "#79c0ff",
               "#56d364", "#e3b341", "#ff7b72", "#ffa657"]
    return palette[sum(ord(c) for c in net) % len(palette)]


def render_schematic(graph: dict[str, Any], pins: dict[str, dict[str, tuple[float, float]]] | None = None,
                     title: str | None = None) -> str:
    """渲染原理图 SVG。

    graph: {"components":[{ref,value,x,y,pins:[...]}], "nets":[{name,pins:[(ref,pad)]}]}
    pins: 可选，{ref:{pad:(x,y)}} 引脚坐标；无则用组件周围均匀分布。
    """
    comps = graph.get("components", [])
    nets = graph.get("nets", [])
    title = title or (graph.get("name", "schematic") + " · 原理图")
    W, H = 1200, 760
    out = [_svg_open(W, H, title)]

    # 组件位置归一化到画布
    xs = [float(c.get("x", 0)) for c in comps]
    ys = [float(c.get("y", 0)) for c in comps]
    minx, maxx = (min(xs), max(xs)) if xs else (0, 1)
    miny, maxy = (min(ys), max(ys)) if ys else (0, 1)
    spanx, spany = max(1.0, maxx - minx), max(1.0, maxy - miny)
    def tx(x: float) -> float: return 120 + (float(x) - minx) / spanx * 900
    def ty(y: float) -> float: return 90 + (float(y) - miny) / spany * 560

    # 连线（若 pins 提供）
    if pins:
        for net in nets:
            name = net.get("name", "")
            color = _net_color(name)
            pts = []
            for ref, pad in net.get("pins", []):
                if ref in pins and str(pad) in pins[ref]:
                    px, py = pins[ref][str(pad)]
                    pts.append((tx(px), ty(py)))
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                           f'stroke="{color}" stroke-width="2" opacity="0.85"/>')
            for (x, y) in pts:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{color}"/>')

    # 器件框
    for c in comps:
        ref = str(c.get("ref", "?"))
        value = str(c.get("value", "") or c.get("footprint", {}).get("name", ""))
        x, y = tx(c.get("x", 0)), ty(c.get("y", 0))
        out.append(f'<rect x="{x-46:.1f}" y="{y-20:.1f}" width="92" height="40" rx="4" '
                   f'fill="#161b22" stroke="#8b949e" stroke-width="1.5"/>')
        out.append(f'<text x="{x:.1f}" y="{y-3:.1f}" fill="#79c0ff" font-size="13" text-anchor="middle">{escape(ref)}</text>')
        out.append(f'<text x="{x:.1f}" y="{y+12:.1f}" fill="#8b949e" font-size="10" text-anchor="middle">{escape(value[:18])}</text>')

    # 网络图例
    for i, net in enumerate(nets[:10]):
        name = net.get("name", "")
        y = 90 + i * 22
        out.append(f'<circle cx="1050" cy="{y-4}" r="4" fill="{_net_color(name)}"/>')
        out.append(f'<text x="1062" y="{y}" fill="#c9d1d9" font-size="12">{escape(name)}</text>')
    out.append(f'<text x="16" y="740" fill="#8b949e" font-size="12">'
               f'{len(comps)} 器件 · {len(nets)} 网络 · lcv 语义图渲染</text>')
    out.append('</svg>')
    return "\n".join(out)


def render_pcb(graph: dict[str, Any], title: str | None = None) -> str:
    """渲染 PCB SVG：板框 + 焊盘 + 走线 + 网络着色。"""
    comps = graph.get("components", [])
    tracks = graph.get("tracks", [])
    outline = graph.get("outline", [])
    title = title or (graph.get("name", "pcb") + " · PCB")
    W, H = 1200, 760
    out = [_svg_open(W, H, title)]

    # 收集所有坐标确定缩放
    coords: list[tuple[float, float]] = []
    for c in comps:
        coords.append((float(c.get("x", 0)), float(c.get("y", 0))))
    for t in tracks:
        coords += [(float(t.get("x1", 0)), float(t.get("y1", 0))),
                   (float(t.get("x2", 0)), float(t.get("y2", 0)))]
    if not coords:
        coords = [(0, 0), (1, 1)]
    minx, maxx = min(c[0] for c in coords), max(c[0] for c in coords)
    miny, maxy = min(c[1] for c in coords), max(c[1] for c in coords)
    spanx, spany = max(1.0, maxx - minx), max(1.0, maxy - miny)
    def tx(x: float) -> float: return 120 + (float(x) - minx) / spanx * 900
    def ty(y: float) -> float: return 80 + (float(y) - miny) / spany * 600

    # 板框（若有）
    if outline:
        pts = []
        for seg in outline:
            pts += [(tx(seg.get("x1", 0)), ty(seg.get("y1", 0))),
                    (tx(seg.get("x2", 0)), ty(seg.get("y2", 0)))]
        if pts:
            poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
            out.append(f'<polyline points="{poly}" fill="none" stroke="#3fb950" stroke-width="3"/>')

    # 走线
    for t in tracks:
        net = str(t.get("net", ""))
        color = _net_color(net)
        layer = t.get("layer", 1)
        dash = '' if layer == 1 else ' stroke-dasharray="6,4"'
        out.append(f'<line x1="{tx(t.get("x1",0)):.1f}" y1="{ty(t.get("y1",0)):.1f}" '
                   f'x2="{tx(t.get("x2",0)):.1f}" y2="{ty(t.get("y2",0)):.1f}" '
                   f'stroke="{color}" stroke-width="3"{dash} opacity="0.8"/>')

    # 器件焊盘
    for c in comps:
        ref = str(c.get("ref", "?"))
        x, y = tx(c.get("x", 0)), ty(c.get("y", 0))
        fp = c.get("footprint", {}).get("name", "")
        out.append(f'<rect x="{x-30:.1f}" y="{y-12:.1f}" width="60" height="24" rx="2" '
                   f'fill="#161b22" stroke="#8b949e" stroke-width="1"/>')
        out.append(f'<text x="{x:.1f}" y="{y+4:.1f}" fill="#79c0ff" font-size="11" text-anchor="middle">{escape(ref)}</text>')

    out.append(f'<text x="16" y="740" fill="#8b949e" font-size="12">'
               f'{len(comps)} 器件 · {len(tracks)} 走线 · 实线=顶层 虚线=底层 · lcv 语义图渲染</text>')
    out.append('</svg>')
    return "\n".join(out)
