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


def _split_pin(item: Any) -> tuple[str, str] | None:
    """把网络引脚条目归一化成 (ref, pad)。

    兼容三种写法：
      - ``["U1", "3"]`` / ``("U1", 3)``  —— 规范二元组
      - ``{"ref": "U1", "pad": "3"}``     —— 字典形式
      - ``"U1.3"``                        —— 点号简写（导出脚本常见）
    无法识别时返回 None，由调用方跳过。
    """
    if isinstance(item, (list, tuple)) and len(item) == 2:
        return str(item[0]), str(item[1])
    if isinstance(item, dict):
        ref = item.get("ref") or item.get("designator") or item.get("component")
        pad = item.get("pad") if item.get("pad") is not None else item.get("number", item.get("num"))
        if ref is None or pad is None:
            return None
        return str(ref), str(pad)
    if isinstance(item, str) and "." in item:
        ref, _, pad = item.rpartition(".")
        if ref:
            return ref, pad
    return None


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
            for item in net.get("pins", []):
                sp = _split_pin(item)
                if sp is None:
                    continue
                ref, pad = sp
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


def _outline_points(outline: Any) -> list[tuple[float, float]]:
    """把板框归一成点序列。

    兼容两种表示：
      - 规范扁平数组 `[x0, y0, x1, y1, ...]`（graph_from_json / export_graph.js 产出）
      - 线段对象列表 `[{"x1":..,"y1":..,"x2":..,"y2":..}, ...]`
    """
    pts: list[tuple[float, float]] = []
    if not outline:
        return pts
    if isinstance(outline[0], dict):
        for seg in outline:
            pts.append((float(seg.get("x1", 0)), float(seg.get("y1", 0))))
            pts.append((float(seg.get("x2", 0)), float(seg.get("y2", 0))))
        return pts
    flat = [float(v) for v in outline]
    for i in range(0, len(flat) - 1, 2):
        pts.append((flat[i], flat[i + 1]))
    return pts


def _pour_points(polygon: Any) -> list[tuple[float, float]]:
    """把覆铜轮廓归一成点序列（扁平数组）。"""
    if not polygon:
        return []
    flat = [float(v) for v in polygon]
    return [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 1, 2)]


def render_pcb(graph: dict[str, Any], title: str | None = None) -> str:
    """渲染 PCB SVG：板框 + 铺铜 + 过孔 + 走线 + 器件，网络着色。"""
    comps = graph.get("components", [])
    tracks = graph.get("tracks", [])
    vias = graph.get("vias", [])
    pours = graph.get("pours", [])
    outline = _outline_points(graph.get("outline", []))
    title = title or (graph.get("name", "pcb") + " · PCB")
    W, H = 1200, 760
    out = [_svg_open(W, H, title)]

    # 收集所有坐标确定缩放（板框优先，保证整板可见）
    coords: list[tuple[float, float]] = list(outline)
    for c in comps:
        coords.append((float(c.get("x", 0)), float(c.get("y", 0))))
    for t in tracks:
        coords += [(float(t.get("x1", 0)), float(t.get("y1", 0))),
                   (float(t.get("x2", 0)), float(t.get("y2", 0)))]
    for v in vias:
        coords.append((float(v.get("x", 0)), float(v.get("y", 0))))
    if not coords:
        coords = [(0, 0), (1, 1)]
    minx, maxx = min(c[0] for c in coords), max(c[0] for c in coords)
    miny, maxy = min(c[1] for c in coords), max(c[1] for c in coords)
    spanx, spany = max(1.0, maxx - minx), max(1.0, maxy - miny)
    # EDA 板坐标 Y 向上为正，SVG Y 向下为正 —— 这里翻转，保证渲染与实际板面一致
    def tx(x: float) -> float: return 120 + (float(x) - minx) / spanx * 900
    def ty(y: float) -> float: return 80 + (maxy - float(y)) / spany * 600

    # 铺铜（先画，压在走线下面；底层半透明 + 虚线边框）
    for p in pours:
        pts = _pour_points(p.get("polygon"))
        if len(pts) < 3:
            continue
        color = _net_color(str(p.get("net", "")))
        layer = p.get("layer", 1)
        poly = " ".join(f"{tx(x):.1f},{ty(y):.1f}" for x, y in pts)
        dash = '' if layer == 1 else ' stroke-dasharray="4,4"'
        out.append(f'<polygon points="{poly}" fill="{color}" fill-opacity="0.13" '
                   f'stroke="{color}" stroke-width="1.5" stroke-opacity="0.55"{dash}/>')

    # 板框（若有）
    if len(outline) >= 2:
        poly = " ".join(f"{tx(x):.1f},{ty(y):.1f}" for x, y in outline)
        out.append(f'<polyline points="{poly}" fill="none" stroke="#3fb950" stroke-width="3"/>')

    # 走线（线宽按比例映射，电源线明显粗于信号线）
    for t in tracks:
        net = str(t.get("net", ""))
        color = _net_color(net)
        layer = t.get("layer", 1)
        dash = '' if layer == 1 else ' stroke-dasharray="6,4"'
        width = max(2.0, min(9.0, float(t.get("width", 10)) / 6.0))
        out.append(f'<line x1="{tx(t.get("x1",0)):.1f}" y1="{ty(t.get("y1",0)):.1f}" '
                   f'x2="{tx(t.get("x2",0)):.1f}" y2="{ty(t.get("y2",0)):.1f}" '
                   f'stroke="{color}" stroke-width="{width:.1f}"{dash} opacity="0.85"/>')

    # 过孔
    for v in vias:
        color = _net_color(str(v.get("net", "")))
        r = max(3.0, min(8.0, float(v.get("diameter", 24)) / 5.0))
        out.append(f'<circle cx="{tx(v.get("x",0)):.1f}" cy="{ty(v.get("y",0)):.1f}" r="{r:.1f}" '
                   f'fill="#0d1117" stroke="{color}" stroke-width="2"/>')

    # 器件焊盘
    for c in comps:
        ref = str(c.get("ref", "?"))
        x, y = tx(c.get("x", 0)), ty(c.get("y", 0))
        out.append(f'<rect x="{x-30:.1f}" y="{y-12:.1f}" width="60" height="24" rx="2" '
                   f'fill="#161b22" stroke="#8b949e" stroke-width="1"/>')
        out.append(f'<text x="{x:.1f}" y="{y+4:.1f}" fill="#79c0ff" font-size="11" text-anchor="middle">{escape(ref)}</text>')

    # 网络图例
    seen: list[str] = []
    for n in graph.get("nets", []):
        name = str(n.get("name", ""))
        if name and name not in seen:
            seen.append(name)
    for i, name in enumerate(seen[:12]):
        y = 96 + i * 22
        out.append(f'<circle cx="1050" cy="{y-4}" r="4" fill="{_net_color(name)}"/>')
        out.append(f'<text x="1062" y="{y}" fill="#c9d1d9" font-size="12">{escape(name)}</text>')

    out.append(f'<text x="16" y="740" fill="#8b949e" font-size="12">'
               f'{len(comps)} 器件 · {len(tracks)} 走线 · {len(vias)} 过孔 · {len(pours)} 铺铜 · '
               f'实线=顶层 虚线=底层 · lcv 语义图渲染</text>')
    out.append('</svg>')
    return "\n".join(out)
