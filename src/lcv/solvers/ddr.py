"""DDR 拓扑与 Skew 核查修复（验收项 3.1 / 3.2）。

拓扑识别：
- Fly-by：地址/命令/时钟线依次经过多个颗粒（一条主干 + 短分支）。
- T 型：从控制器出发在某点分成两支。
- 字节组：按 DQ[0:7] + DQS/DM 的位号前缀归属。

Skew 核查：
- 几何长度 + 有效介电常数 → 传播延时（ps）。
- 同字节组内 DQ 线相对 DQS 的延时差 = skew。
- 阈值：DDR3/DDR4 典型 byte lane skew 容差（可配置，默认 ±50ps）。

修复（3.2）：
- 对超差的短线，用蛇形绕线（serpentine）补偿长度，使延时进入阈值。
- 修复后原地复算，输出裕量改善量。
- 绕线几何：在原走线中点附近插入方波折线；锁定的图元不动。
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass
from typing import Any, Optional

from ..graph.model import SemanticGraph, Track
from .impedance import delay_ps_per_mm, mil_to_mm


@dataclass
class ByteLane:
    name: str            # 如 DQ0
    dq_nets: list[str]
    dqs_net: Optional[str]
    dm_net: Optional[str]
    tracks: list[Track]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "dq_nets": self.dq_nets,
            "dqs_net": self.dqs_net,
            "dm_net": self.dm_net,
            "track_count": len(self.tracks),
        }


@dataclass
class SkewResult:
    lane: str
    reference_net: str
    reference_delay_ps: float
    per_net_delay_ps: dict[str, float]
    per_net_skew_ps: dict[str, float]
    max_skew_ps: float
    threshold_ps: float
    violations: list[str]
    margin_ps: float     # 阈值 - max_skew（正=有余量）

    def to_dict(self) -> dict[str, Any]:
        return {
            "lane": self.lane,
            "reference_net": self.reference_net,
            "reference_delay_ps": round(self.reference_delay_ps, 3),
            "per_net_delay_ps": {k: round(v, 3) for k, v in self.per_net_delay_ps.items()},
            "per_net_skew_ps": {k: round(v, 3) for k, v in self.per_net_skew_ps.items()},
            "max_skew_ps": round(self.max_skew_ps, 3),
            "threshold_ps": round(self.threshold_ps, 3),
            "violations": self.violations,
            "margin_ps": round(self.margin_ps, 3),
        }


def _delay_ps(track: Track, er_eff: float = 3.0) -> float:
    """走线传播延时（ps）。"""
    return delay_ps_per_mm(er_eff) * mil_to_mm(track.length())


def extract_byte_lanes(graph: SemanticGraph, dq_prefix: str = "DQ") -> list[ByteLane]:
    """按 DQ 位号前缀提取字节组。DQ0..DQ7 + DQS0 + DM0 → lane 0。"""
    lanes: dict[int, ByteLane] = {}
    net_re = re.compile(rf"^{re.escape(dq_prefix)}(\d+)$")
    dqs_re = re.compile(rf"^{re.escape(dq_prefix)}S(\d+)$")
    dm_re = re.compile(rf"^DM(\d+)$")
    for n in graph.net_names():
        m = net_re.match(n)
        if m:
            idx = int(m.group(1)) // 8  # DQ0-7 → lane 0
            lane = lanes.setdefault(idx, ByteLane(f"DQ{idx}", [], None, None, []))
            lane.dq_nets.append(n)
            continue
        m = dqs_re.match(n)
        if m:
            idx = int(m.group(1))
            lane = lanes.setdefault(idx, ByteLane(f"DQ{idx}", [], None, None, []))
            lane.dqs_net = n
            continue
        m = dm_re.match(n)
        if m:
            idx = int(m.group(1))
            lane = lanes.setdefault(idx, ByteLane(f"DQ{idx}", [], None, None, []))
            lane.dm_net = n
    # 关联走线（group 内所有网络的走线）
    for lane in lanes.values():
        group_nets = set(lane.dq_nets) | ({lane.dqs_net} if lane.dqs_net else set()) | ({lane.dm_net} if lane.dm_net else set())
        lane.tracks = [t for t in graph.tracks if t.net in group_nets]
        lane.dq_nets.sort()
    return [lanes[k] for k in sorted(lanes)]


def infer_topology(graph: SemanticGraph, lane: ByteLane) -> str:
    """判别 Fly-by / T 型（简化几何判别：分支点数量）。

    Fly-by：DQ 线一般点对点；地址线呈链状。这里按 lane 内走线端点聚集度判别：
    - 多条线共用一个端点（T 分支点）→ T 型
    - 端点依次相连（ chained）→ Fly-by
    - 否则点对点（point-to-point）
    """
    endpoints: dict[tuple[float, float], int] = {}
    for t in lane.tracks:
        for key in ((round(t.x1, 2), round(t.y1, 2)), (round(t.x2, 2), round(t.y2, 2))):
            endpoints[key] = endpoints.get(key, 0) + 1
    branching = [p for p, c in endpoints.items() if c >= 3]
    if branching:
        return "T"
    chained = [p for p, c in endpoints.items() if c == 2]
    if len(chained) >= 2:
        return "fly-by"
    return "point-to-point"


def check_skew(graph: SemanticGraph, lane: ByteLane, *, threshold_ps: float = 50.0,
               er_eff: float = 3.0) -> SkewResult:
    """核查某个字节组的 skew。参考线取 DQS（无则取组内最长 DQ）。"""
    delay_by_net: dict[str, float] = {}
    for t in lane.tracks:
        delay_by_net[t.net] = delay_by_net.get(t.net, 0.0) + _delay_ps(t, er_eff)
    ref_net = lane.dqs_net or (max(delay_by_net, key=delay_by_net.get) if delay_by_net else "")
    ref_delay = delay_by_net.get(ref_net, 0.0)
    skews = {n: d - ref_delay for n, d in delay_by_net.items() if n != ref_net}
    max_skew = max((abs(v) for v in skews.values()), default=0.0)
    violations = [n for n, v in skews.items() if abs(v) > threshold_ps]
    return SkewResult(
        lane=lane.name, reference_net=ref_net, reference_delay_ps=ref_delay,
        per_net_delay_ps=delay_by_net, per_net_skew_ps=skews,
        max_skew_ps=max_skew, threshold_ps=threshold_ps,
        violations=violations, margin_ps=threshold_ps - max_skew,
    )


def _serpentine_length(track: Track, extra_mil: float, amplitude: float = 40.0) -> list[Track]:
    """把一段走线替换为蛇形折线，增加约 extra_mil 的长度。

    返回若干段 Track（id Suffix 编号）。锁定的图元不在此处理。
    """
    x1, y1, x2, y2 = track.x1, track.y1, track.x2, track.y2
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L <= 0:
        return []
    ux, uy = dx / L, dy / L
    px, py = -uy, ux  # 法向

    # 固定折返对数（4 对），只调振幅 —— 保证总长随振幅单调增，二分可收敛
    pairs = 4
    n_pts = pairs * 2
    step = L / (n_pts + 1)

    def build(amp: float) -> tuple[list[tuple[float, float]], float]:
        pts = [(x1, y1)]
        sign = 1
        for i in range(1, n_pts + 1):
            bx = x1 + ux * (step * i)
            by = y1 + uy * (step * i)
            pts.append((bx + px * amp * sign, by + py * amp * sign))
            sign = -sign
        pts.append((x2, y2))
        total = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
        return pts, total

    # 二分搜索振幅，使折线总长 ≈ 原长 + 目标增量
    lo, hi = 0.1, max(amplitude * 6, extra_mil)
    best_pts, _ = build(hi)
    for _ in range(50):
        mid = (lo + hi) / 2
        pts_mid, total = build(mid)
        if total < L + extra_mil:
            lo = mid
        else:
            hi = mid
            best_pts = pts_mid
    segs = []
    for i in range(len(best_pts) - 1):
        a, b = best_pts[i], best_pts[i + 1]
        segs.append(Track(
            id=f"{track.id}-s{i}", net=track.net, layer=track.layer,
            x1=a[0], y1=a[1], x2=b[0], y2=b[1],
            width=track.width, locked=False,
        ))
    return segs


def fix_skew(graph: SemanticGraph, lane: ByteLane, result: SkewResult, *,
             er_eff: float = 3.0, locked_ids: Optional[set[str]] = None) -> SemanticGraph:
    """对超差网络插入蛇形绕线补偿长度，返回新图（原地复算在调用方 check）。

    策略：对每条超差线，计算需补偿的延时差 → 长度差 → 蛇形折线替换原线。
    """
    locked = locked_ids or set()
    g = copy.deepcopy(graph)
    for net, skew in result.per_net_skew_ps.items():
        if abs(skew) <= result.threshold_ps:
            continue
        # 只补短线（skew<0）；长线超差不在本修复器范围（披露）
        if skew > 0:
            continue
        needed_ps = -skew
        needed_mm = needed_ps / delay_ps_per_mm(er_eff)
        needed_mil = needed_mm * 39.37007874015748
        candidates = [t for t in g.tracks if t.net == net and t.id not in locked]
        if not candidates:
            continue
        t = max(candidates, key=lambda x: x.length())
        idx = g.tracks.index(t)
        segs = _serpentine_length(t, needed_mil)
        if segs:
            g.tracks[idx:idx + 1] = segs
            g.meta = {**g.meta, "skew_fix": f"{lane.name}/{net}", "added_length_mil": round(needed_mil, 2)}
    return g


def ddr_report(graph: SemanticGraph, *, threshold_ps: float = 50.0,
               er_eff: float = 3.0) -> dict[str, Any]:
    """DDR 拓扑 + Skew 总报告。"""
    lanes = extract_byte_lanes(graph)
    out = []
    for lane in lanes:
        res = check_skew(graph, lane, threshold_ps=threshold_ps, er_eff=er_eff)
        out.append({
            "lane": lane.to_dict(),
            "topology": infer_topology(graph, lane),
            "skew": res.to_dict(),
        })
    return {
        "lanes": out,
        "summary": {
            "lane_count": len(lanes),
            "total_violations": sum(len(x["skew"]["violations"]) for x in out),
            "worst_margin_ps": round(min((x["skew"]["margin_ps"] for x in out), default=0), 3),
        },
    }
