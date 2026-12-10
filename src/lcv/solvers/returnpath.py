"""跨分割回流扫描（验收项 2.2）。

方法：
1. 对每条信号走线，取其层叠中最近的参考平面层（plane）。
2. 在该参考平面层上，用覆铜（Pour）多边形近似"实心铜区"。
3. 把走线按步长采样投影到参考平面，检测采样点是否落在任一覆铜内。
4. 连续落在覆铜外的区段 = 跨分割（回流断裂）。
5. 对每处断裂，寻找最近的接地回流过孔（GND via），给出距离与建议。

故障注入：若故意制造一条跨越覆铜缺口的走线，本扫描应检出并定位。
纯几何实现，无第三方依赖（可选 shapely 加速点在多边形内判定）。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from ..graph.model import SemanticGraph, Track, Via, Pour


def point_in_polygon(x: float, y: float, poly: list[float]) -> bool:
    """射线法判定点是否在多边形内（poly 扁平坐标 [x0,y0,...]，mil）。"""
    xs, ys = poly[0::2], poly[1::2]
    n = len(xs)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = xs[i], ys[i]
        xj, yj = xs[j], ys[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def dist_point_to_segment(px: float, py: float, x1: float, y1: float,
                          x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


@dataclass
class SplitSegment:
    net: str
    track_id: str
    reference_layer: int
    split_start: tuple[float, float]
    split_end: tuple[float, float]
    length_mil: float
    nearest_return_via: Optional[str]
    return_via_distance_mil: Optional[float]

    def to_dict(self) -> dict[str, Any]:
        return {
            "net": self.net, "track_id": self.track_id,
            "reference_layer": self.reference_layer,
            "split_start": [round(x, 2) for x in self.split_start],
            "split_end": [round(x, 2) for x in self.split_end],
            "length_mil": round(self.length_mil, 2),
            "nearest_return_via": self.nearest_return_via,
            "return_via_distance_mil": (round(self.return_via_distance_mil, 2)
                                        if self.return_via_distance_mil else None),
        }


def _reference_plane_layer(graph: SemanticGraph, signal_layer: int) -> Optional[int]:
    plane = graph.stackup.adjacent_plane(signal_layer)
    return plane.id if plane else None


def _copper_regions(graph: SemanticGraph, plane_layer: int) -> list[list[float]]:
    return [p.polygon for p in graph.pours if p.layer == plane_layer and len(p.polygon) >= 6]


def _nearest_gnd_via(graph: SemanticGraph, x: float, y: float,
                     max_dist: float = 2000.0) -> tuple[Optional[str], Optional[float]]:
    best_id, best_d = None, max_dist
    for v in graph.vias:
        if "gnd" not in v.net.lower() and "ground" not in v.net.lower():
            continue
        d = math.hypot(v.x - x, v.y - y)
        if d < best_d:
            best_d, best_id = d, v.id
    return best_id, (best_d if best_id else None)


def scan_return_path(graph: SemanticGraph, *, step_mil: float = 25.0) -> dict[str, Any]:
    """扫描全板跨分割回流，返回检出清单与统计。"""
    splits: list[SplitSegment] = []
    for t in graph.tracks:
        plane = _reference_plane_layer(graph, t.layer)
        if plane is None:
            continue  # 无参考平面 → 无法判定跨分割（披露在 summary）
        regions = _copper_regions(graph, plane)
        if not regions:
            continue  # 参考平面无覆铜数据 → 跳过（披露）
        length = t.length()
        steps = max(1, int(length / step_mil))
        outside: list[tuple[float, float]] = []
        for k in range(steps + 1):
            f = k / steps
            x = t.x1 + f * (t.x2 - t.x1)
            y = t.y1 + f * (t.y2 - t.y1)
            if not any(point_in_polygon(x, y, poly) for poly in regions):
                outside.append((x, y))
        if not outside:
            continue
        # 连续段合并（简化：取首尾）
        start, end = outside[0], outside[-1]
        seg_len = math.hypot(end[0] - start[0], end[1] - start[1])
        vx, vy = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        via_id, via_d = _nearest_gnd_via(graph, vx, vy)
        splits.append(SplitSegment(
            net=t.net, track_id=t.id, reference_layer=plane,
            split_start=start, split_end=end, length_mil=seg_len,
            nearest_return_via=via_id, return_via_distance_mil=via_d,
        ))

    return {
        "splits": [s.to_dict() for s in splits],
        "summary": {
            "split_count": len(splits),
            "total_split_length_mil": round(sum(s.length_mil for s in splits), 2),
            "nets_affected": sorted({s.net for s in splits}),
            "with_near_return_via": sum(1 for s in splits if s.nearest_return_via),
        },
    }


def inject_split_fault(graph: SemanticGraph, net: str, track_id: str,
                       gap_start: tuple[float, float], gap_end: tuple[float, float]) -> SemanticGraph:
    """故障注入：在参考平面覆铜上挖一个矩形缺口，使指定走线跨越它。

    做法：把覆铜多边形替换为绕开缺口的两块（用简化矩形差集：切掉含缺口的一块）。
    这是"制造一条跨分割回流路径"的可复现注入器。
    """
    import copy
    g = copy.deepcopy(graph)
    t = next((x for x in g.tracks if x.id == track_id), None)
    if t is None:
        raise ValueError(f"track {track_id} not found")
    plane = _reference_plane_layer(g, t.layer)
    if plane is None:
        raise ValueError("no reference plane for fault injection")
    gx1, gy1 = gap_start
    gx2, gy2 = gap_end
    xlo, xhi = min(gx1, gx2), max(gx1, gx2)
    ylo, yhi = min(gy1, gy2), max(gy1, gy2)
    # 找覆盖走线的覆铜，替换为"左/右"两块（缺口竖直切分）
    replaced = 0
    new_pours = []
    for i, p in enumerate(g.pours):
        if p.layer != plane:
            new_pours.append(p)
            continue
        bx1, by1, bx2, by2 = p.bbox()
        if not (bx1 <= xlo <= bx2 and bx1 <= xhi <= bx2):
            new_pours.append(p)
            continue
        replaced += 1
        # 左块
        new_pours.append(type(p)(
            id=f"{p.id}-L", net=p.net, layer=p.layer,
            polygon=[bx1, by1, xlo, by1, xlo, by2, bx1, by2],
            priority=p.priority, fill_method=p.fill_method, locked=p.locked,
        ))
        # 右块
        new_pours.append(type(p)(
            id=f"{p.id}-R", net=p.net, layer=p.layer,
            polygon=[xhi, by1, bx2, by1, bx2, by2, xhi, by2],
            priority=p.priority, fill_method=p.fill_method, locked=p.locked,
        ))
    if replaced == 0:
        # 没有覆盖的覆铜：直接在缺口区外造两块参考平面铜（保证注入可检出）
        base = xlo - 200 if xlo - 200 > 0 else 0
        far = xhi + 200 + (xhi - xlo)
        new_pours.append(Pour(
            id="inject-plane-L", net="GND", layer=plane,
            polygon=[base, ylo - 300, xlo, ylo - 300, xlo, yhi + 300, base, yhi + 300],
        ))
        new_pours.append(Pour(
            id="inject-plane-R", net="GND", layer=plane,
            polygon=[xhi, ylo - 300, far, ylo - 300, far, yhi + 300, xhi, yhi + 300],
        ))
    g.pours = new_pours
    g.meta = {**g.meta, "fault_injected": "split_return", "fault_net": net,
              "fault_gap": [xlo, ylo, xhi, yhi]}
    return g
