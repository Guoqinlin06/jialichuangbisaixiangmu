"""真实 DRC 复验适配器（替代原来自跳过护栏）。

两种后端：
1. EDADrcBackend — 调用 lceda-pro checkDetailed（阶段1实测可用），真实 DRC。
2. GeometryDrcBackend — 纯几何近似（离线/CI/无客户端时）：
   - 不同网络走线中心距 < (w1+w2)/2 + clearance → 短路风险
   - 同网络但端点悬空（无过孔/焊盘接续）→ 开路风险
   - 走线跨参考平面缺口 → 回流断裂（复用 returnpath）

严格模式：Transaction 默认要求真实 DRC；离线几何后端须显式 opt-in，
并在报告中标注 backend 与近似性质，避免"假护栏"。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable, Optional

from .graph.model import SemanticGraph


@dataclass
class DRCResult:
    backend: str
    total: int
    violations: list[dict[str, Any]]
    state: str = "checked"

    @property
    def ok(self) -> bool:
        return self.total == 0

    def to_dict(self) -> dict[str, Any]:
        return {"backend": self.backend, "state": self.state, "total": self.total,
                "violations": self.violations[:20]}


def _seg_dist(x1, y1, x2, y2, u1, v1, u2, v2) -> float:
    """线段最短距离（采样近似：端点+中点互测 + 线段相交判定）。"""
    def pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    pts_a = [(x1, y1), ((x1 + x2) / 2, (y1 + y2) / 2), (x2, y2)]
    pts_b = [(u1, v1), ((u1 + u2) / 2, (v1 + v2) / 2), (u2, v2)]
    return min(
        min(pt_seg(px, py, u1, v1, u2, v2) for px, py in pts_a),
        min(pt_seg(px, py, x1, y1, x2, y2) for px, py in pts_b),
    )


class GeometryDrcBackend:
    """离线几何 DRC 近似后端。明确标注：近似，不替代 EDA 原生 DRC。"""

    def __init__(self, clearance_mil: float = 6.0):
        self.clearance_mil = clearance_mil

    def __call__(self, graph: SemanticGraph) -> DRCResult:
        from .solvers.returnpath import scan_return_path
        violations: list[dict[str, Any]] = []
        tracks = graph.tracks
        # 短路风险：不同网络走线过近（同层）
        for i, a in enumerate(tracks):
            for b in tracks[i + 1:]:
                if a.layer != b.layer or a.net == b.net:
                    continue
                d = _seg_dist(a.x1, a.y1, a.x2, a.y2, b.x1, b.y1, b.x2, b.y2)
                need = (a.width + b.width) / 2 + self.clearance_mil
                if d < need:
                    violations.append({"kind": "short_risk", "a": a.id, "b": b.id,
                                       "distance_mil": round(d, 2), "required_mil": round(need, 2)})
        # 开路风险：网络的走线端点既无过孔同位置、也无同网络其他走线接续
        for net in graph.net_names():
            segs = [t for t in tracks if t.net == net]
            if not segs:
                continue
            vias = [(v.x, v.y) for v in graph.vias if v.net == net]
            endpoints = [(t.x1, t.y1) for t in segs] + [(t.x2, t.y2) for t in segs]
            for x, y in endpoints:
                near_via = any(math.hypot(x - vx, y - vy) < 15 for vx, vy in vias)
                near_track = any(
                    (abs(x - t.x1) < 2 and abs(y - t.y1) < 2) or
                    (abs(x - t.x2) < 2 and abs(y - t.y2) < 2)
                    for t in segs
                )
                if not near_via and not near_track:
                    violations.append({"kind": "open_risk", "net": net,
                                       "at": [round(x, 2), round(y, 2)]})
                    break  # 每网络只报一次，避免噪声
        # 回流断裂
        rp = scan_return_path(graph)
        for s in rp["splits"]:
            violations.append({"kind": "return_path_split", "net": s["net"],
                               "track": s["track_id"], "length_mil": s["length_mil"]})
        return DRCResult(backend="geometry_approx", total=len(violations),
                         violations=violations, state="approx_check")


class EDADrcBackend:
    """真实 EDA DRC：lceda-pro invoke --code-file drc_check.js。"""

    def __init__(self, session: str, script_path: str | None = None):
        self.session = session
        self.script_path = script_path

    def __call__(self, graph: SemanticGraph) -> DRCResult:
        from .graph.builder import run_invoke
        script = self.script_path or _default_script()
        env = run_invoke(self.session, script)
        if not env.get("ok"):
            raise RuntimeError(f"EDA DRC invoke failed: {env.get('error')}")
        v = env.get("value") or {}
        if not v.get("ok"):
            raise RuntimeError(f"EDA DRC business failure: {v.get('error')}")
        r = v.get("drc") or {}
        return DRCResult(backend="lceda-pro/checkDetailed",
                         total=int(r.get("totalCount", 0)),
                         violations=list(r.get("violations", []))[:50],
                         state=str(r.get("state", "unknown")))


def _default_script():
    from pathlib import Path
    from .graph.builder import find_probe_script
    return find_probe_script("drc_check.js")


def make_drc_backend(kind: str = "geometry", *, session: str | None = None,
                     clearance_mil: float = 6.0) -> Callable[[SemanticGraph], DRCResult]:
    """工厂：geometry（离线近似）| eda（真实）| none（禁用，仅显式）。"""
    if kind == "geometry":
        return GeometryDrcBackend(clearance_mil)
    if kind == "eda":
        if not session:
            raise ValueError("eda DRC requires session id")
        return EDADrcBackend(session)
    if kind == "none":
        raise ValueError("DRC backend disabled; use Transaction(require_drc=False) explicitly")
    raise ValueError(f"unknown drc backend: {kind}")


def default_drc_backend(*, prefer_eda: bool = True) -> Callable[[SemanticGraph], DRCResult]:
    """自动选择：有可用 EDA 会话 → 真实 DRC；否则几何近似（报告标注近似）。

    prefer_eda=False 可强制离线（CI 用），避免 CI 依赖客户端。
    """
    if prefer_eda:
        try:
            import shutil, json, subprocess
            if shutil.which("lceda-pro"):
                p = subprocess.run(["lceda-pro", "session", "list"], capture_output=True,
                                   text=True, encoding="utf-8", errors="replace", timeout=10)
                for line in p.stdout.splitlines():
                    if line.strip().startswith("{"):
                        meta = json.loads(line)
                        sessions = meta.get("value") or []
                        if sessions and sessions[0].get("sessionId"):
                            return EDADrcBackend(sessions[0]["sessionId"])
                        break
        except Exception:
            pass
    return GeometryDrcBackend()
