"""双通道构图一致性门禁（立项 EDA 接入要求）。

立项原文：「CLI 主通道，.eprj3 离线为降级与交叉校验；双通道构图后比对
关键指标，超阈值拒绝写回。」

本模块实现门禁决策，指标沿用阶段 1 已定义的 5 项：
  1. 器件数   2. 网络数   3. 走线总长   4. 铜皮面积   5. 过孔数

阈值策略：计数类允许绝对差 0（严格）；几何类（总长/面积）允许相对偏差
可配置（默认 2%，因浮点/分割图元可能带来微小差异）。

门禁结果直接决定能否写回：gate.allow_write_back = all(within tolerance)。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .graph.model import SemanticGraph


@dataclass
class MetricComparison:
    name: str
    cli_value: float
    alt_value: float
    abs_diff: float
    rel_diff_pct: float
    tolerance_abs: float
    tolerance_rel_pct: float
    within: bool

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "cli": round(self.cli_value, 3),
                "alt": round(self.alt_value, 3), "abs_diff": round(self.abs_diff, 3),
                "rel_diff_pct": round(self.rel_diff_pct, 3),
                "tolerance_abs": self.tolerance_abs,
                "tolerance_rel_pct": self.tolerance_rel_pct,
                "within": self.within}


@dataclass
class DualChannelGate:
    allow_write_back: bool
    comparisons: list[MetricComparison]
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {"allow_write_back": self.allow_write_back,
                "comparisons": [c.to_dict() for c in self.comparisons],
                "reason": self.reason,
                "failed_metrics": [c.name for c in self.comparisons if not c.within]}


def compare_graphs(cli_graph: SemanticGraph, alt_graph: SemanticGraph, *,
                   count_tolerance: int = 0, geometry_tolerance_pct: float = 2.0) -> DualChannelGate:
    """比对两通道构图的 5 项指标，产出写回门禁决策。

    count_tolerance: 计数类指标允许的绝对差（默认 0，严格一致）。
    geometry_tolerance_pct: 几何类允许的相对偏差百分比（默认 2%）。
    """
    a, b = cli_graph.metrics(), alt_graph.metrics()
    specs = [
        ("component_count", count_tolerance, 0.0),
        ("net_count", count_tolerance, 0.0),
        ("track_total_length_mil", 0.0, geometry_tolerance_pct),
        ("pour_total_area_mil2", 0.0, geometry_tolerance_pct),
        ("via_count", count_tolerance, 0.0),
    ]
    comps = []
    for name, abs_tol, rel_tol in specs:
        av, bv = float(a[name]), float(b[name])
        d = abs(av - bv)
        rel = (d / abs(av) * 100) if abs(av) > 1e-9 else (0.0 if d == 0 else 100.0)
        # 计数类(specs中rel_tol==0)始终用绝对差; 几何类用相对偏差。
        # 阶段5第6轮修复: 原`abs_tol>0`判断使count_tolerance=0(默认)误走相对分支,
        # 导致50→51过孔(d=1,rel=2%)被误放行。现在按rel_tol==0明确区分类型。
        within = (d <= abs_tol) if rel_tol == 0 else (rel <= rel_tol)
        comps.append(MetricComparison(name, av, bv, d, rel, abs_tol, rel_tol, within))
    allow = all(c.within for c in comps)
    failed = [c.name for c in comps if not c.within]
    return DualChannelGate(
        allow_write_back=allow, comparisons=comps,
        reason="双通道构图一致，允许写回" if allow else
               f"双通道构图不一致（{', '.join(failed)}），拒绝写回",
    )


def gate_for_write_back(before: SemanticGraph, after: SemanticGraph,
                        alt_after: "SemanticGraph | None" = None,
                        **kwargs) -> DualChannelGate:
    """写回前的门禁：after（CLI 通道修复结果）vs alt_after（离线通道构图）。

    若未提供 alt_after，则用 before 作为第二通道的等价输入做"自洽性"检查
    （仅验证 diff 幅度合理，不冒充真实交叉校验，报告如实标注）。
    """
    if alt_after is None:
        gate = compare_graphs(after, before, **kwargs)
        gate.reason = "拒绝写回：未提供离线通道构图，无法满足双通道交叉校验要求"
        gate.allow_write_back = False  # 严格：没有真实第二通道就不放行
        return gate
    return compare_graphs(after, alt_after, **kwargs)
