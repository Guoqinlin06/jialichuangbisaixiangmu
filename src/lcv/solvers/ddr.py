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
    # 一个中间连接点即构成链式（源→1 负载，两段）；旧实现要求 >=2，
    # 会把最基本的"两段 fly-by"误判为 point-to-point（2026-12-11 修正）。
    if len(chained) >= 1:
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


def _serpentine_length(track: Track, extra_mil: float, amplitude: float = 40.0,
                       direction: int = 1) -> list[Track]:
    """把一段走线替换为蛇形折线，增加约 extra_mil 的长度。

    返回若干段 Track（id Suffix 编号）。锁定的图元不在此处理。
    """
    x1, y1, x2, y2 = track.x1, track.y1, track.x2, track.y2
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    if L <= 0:
        return []
    ux, uy = dx / L, dy / L
    px, py = -uy * direction, ux * direction  # 法向（direction 选择空旷一侧）

    # 关键约束：相邻蛇形段中心距 = 2*amp 必须 ≥ 线宽 + 安全间距，
    # 否则修复后会产生短路风险（真实 DRC 会检出）。因此振幅有下限。
    min_amp = max(amplitude, track.width + 6.0)  # 线宽 10 + 6mil clearance → 16mil
    target = L + extra_mil

    def build(pairs: int, amp: float) -> tuple[list[tuple[float, float]], float]:
        n_pts = max(2, pairs * 2)
        step = L / (n_pts + 1)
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

    # 先固定最小振幅，找能达到目标长度的最少折返对数（避免过密）
    pairs = 1
    while pairs < 40:
        _, total = build(pairs, min_amp)
        if total >= target:
            break
        pairs += 1
    # 精确微调振幅（只在 ≥ min_amp 范围内二分，保证间距约束）
    lo, hi = min_amp, min_amp * 3
    best_pts, best_total = build(pairs, hi)
    for _ in range(40):
        mid = (lo + hi) / 2
        pts_mid, total = build(pairs, mid)
        if total < target:
            lo = mid
        else:
            hi = mid
            best_pts, best_total = pts_mid, total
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
        # 零长度走线（退化点，EDA 脏数据常见）无法算单位方向向量，
        # 跳过该网络而非让整个修复流程 ZeroDivisionError 崩溃（2026-12-12 修正）。
        if t.length() <= 0:
            continue
        idx = g.tracks.index(t)
        # 选蛇形摆动方向：比较法向两侧到其他网络走线的最近距离，取更空旷一侧
        ux, uy = (t.x2 - t.x1) / t.length(), (t.y2 - t.y1) / t.length()
        px, py = -uy, ux
        mx, my = (t.x1 + t.x2) / 2, (t.y1 + t.y2) / 2
        def clear_side(sign: int) -> float:
            best = 1e9
            for other in g.tracks:
                if other.net == t.net or other.id == t.id:
                    continue
                # 其他线中点到本线法向的投影距离
                ox, oy = (other.x1 + other.x2) / 2 - mx, (other.y1 + other.y2) / 2 - my
                proj = ox * px * sign + oy * py * sign
                if proj > 0:
                    best = min(best, proj)
            return best
        direction = 1 if clear_side(1) >= clear_side(-1) else -1
        # 空间预检：蛇形最小摆幅需 2×(线宽+clearance)，空间不足则拒绝硬塞
        min_half_swing = t.width + 6.0  # 与 _serpentine_length 的 min_amp 一致
        available = clear_side(direction)
        skipped = g.meta.get("skew_fix_skipped", [])
        if available < 2 * min_half_swing:
            skipped.append({"net": net, "reason": "insufficient routing space",
                            "available_mil": round(available, 2),
                            "required_mil": round(2 * min_half_swing, 2)})
            g.meta = {**g.meta, "skew_fix_skipped": skipped}
            continue
        segs = _serpentine_length(t, needed_mil, direction=direction)
        if segs:
            # 板框合法性（阶段5第8轮）：蛇形折点必须在 outline bbox 内，
            # 有板框却越界则放弃本次修复（宁可 skew 超差也不制造越界走线）。
            if g.outline and len(g.outline) >= 8:
                xs = g.outline[0::2]
                ys = g.outline[1::2]
                xlo, xhi = min(xs), max(xs)
                ylo, yhi = min(ys), max(ys)
                pts = [(s.x1, s.y1) for s in segs] + [(segs[-1].x2, segs[-1].y2)]
                if any(not (xlo <= x <= xhi and ylo <= y <= yhi) for x, y in pts):
                    skipped = g.meta.get("skew_fix_skipped", [])
                    skipped.append({"net": net, "reason": "serpentine_outside_board_outline"})
                    g.meta = {**g.meta, "skew_fix_skipped": skipped}
                    continue
            g.tracks[idx:idx + 1] = segs
            g.meta = {**g.meta, "skew_fix": f"{lane.name}/{net}", "added_length_mil": round(needed_mil, 2)}
    return g


def flight_time_report(graph: SemanticGraph, *, er_eff: float = 3.0,
                       tolerance_ps: float = 100.0) -> dict[str, Any]:
    """Fly-by 链路飞行时间核查（补齐验收 3.1 的"飞行时间"字面要求）。

    对每条网络，把其走线按端点相接关系串成链（fly-by），从起点累计传播延时，
    得到到达每个负载节点（端点）的飞行时间。检查：
      - 链路总飞行时间
      - 相邻负载到达时间差（DDR fly-by 要求逐级等间隔，偏差超 tolerance 则告警）
      - 同为地址/命令组的多条链路之间的末端飞行时间差（skew）
    """
    # 按网络分组走线
    by_net: dict[str, list[Track]] = {}
    for t in graph.tracks:
        by_net.setdefault(t.net, []).append(t)

    def chained_order(segs: list[Track]) -> list[Track]:
        """按端点相接顺序串链，返回排序后的段列表。"""
        if not segs:
            return []
        remaining = list(segs)
        order = [remaining.pop(0)]
        while remaining:
            tail = (order[-1].x2, order[-1].y2)
            hit = next((i for i, t in enumerate(remaining)
                        if math.hypot(t.x1 - tail[0], t.y1 - tail[1]) < 2.0), None)
            if hit is None:
                break
            order.append(remaining.pop(hit))
        return order

    results = []
    for net, segs in by_net.items():
        order = chained_order(segs)
        if len(order) < 2:  # 单段无 fly-by 链，只报总延时
            total = sum(_delay_ps(t, er_eff) for t in order)
            results.append({"net": net, "topology": "point-to-point",
                            "segment_count": len(order),
                            "total_flight_ps": round(total, 3),
                            "per_hop_ps": [round(_delay_ps(t, er_eff), 3) for t in order],
                            "hop_skew_ps": 0.0, "violations": []})
            continue
        cum = 0.0
        arrivals = []
        for t in order:
            cum += _delay_ps(t, er_eff)
            arrivals.append(round(cum, 3))
        hops = [round(_delay_ps(t, er_eff), 3) for t in order]
        # 相邻负载到达间隔差：fly-by 要求每段传播延时大致相等
        deviations = [abs(hops[i] - hops[i - 1]) for i in range(1, len(hops))]
        worst = max(deviations, default=0.0)
        violations = [f"hop{i + 1}" for i, d in enumerate(deviations) if d > tolerance_ps]
        results.append({
            "net": net, "topology": "fly-by", "segment_count": len(order),
            "total_flight_ps": round(cum, 3),
            "per_hop_ps": hops,
            "arrival_ps": arrivals,
            "hop_skew_ps": round(worst, 3),
            "tolerance_ps": tolerance_ps,
            "violations": violations,
        })

    # 末端飞行时间差（跨网络）
    endpoint_delays = {r["net"]: r["total_flight_ps"] for r in results}
    max_spread = round(max(endpoint_delays.values(), default=0.0) -
                       min(endpoint_delays.values(), default=0.0), 3)
    return {
        "method": "accumulated segment propagation delay along fly-by chain",
        "assumptions": {"er_eff": er_eff, "hop_tolerance_ps": tolerance_ps},
        "chains": results,
        "summary": {
            "chain_count": len(results),
            "flyby_chain_count": sum(1 for r in results if r["topology"] == "fly-by"),
            "max_end_to_end_spread_ps": max_spread,
            "total_violations": sum(len(r["violations"]) for r in results),
        },
    }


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
    ft = flight_time_report(graph, er_eff=er_eff)
    return {
        "lanes": out,
        "flight_time": ft,
        "summary": {
            "lane_count": len(lanes),
            "total_violations": sum(len(x["skew"]["violations"]) for x in out),
            "worst_margin_ps": round(min((x["skew"]["margin_ps"] for x in out), default=0), 3),
            "max_flight_time_ps": max((c["total_flight_ps"] for c in ft["chains"]), default=0.0),
            "flight_time_violations": sum(len(c["violations"]) for c in ft["chains"]),
        },
    }
