"""阻抗规划求解器（补齐验收 2.1"求解层序/线宽线距"中的规划反解）。

此前 impedance.py 只有正解：给定线宽 → 算阻抗。
规划求解是设计阶段的核心需求：给定目标阻抗 + 叠层材料 → 反推线宽，
并检查制造能力（最小线宽/线距）与相邻网络的耦合约束。

方法：
  - 微带（Hammerstad）/ 带状线（IPC）/ CPW：Z0(w) 单调递减，二分求根稳定。
  - 线距约束：差分/相邻线间距 ≥ 3×介质高度（经验）且 ≥ 制造最小线距。
  - 制造能力：常见 JLCPCB 能力 4/4mil（最小线宽/线距），可配置。

输出候选方案（不同层/不同线宽）与可行性判断，不虚构实测校准。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .impedance import microstrip_z0, stripline_z0, cpw_z0

JLCPCB_MIN_WIDTH_MIL = 4.0
JLCPCB_MIN_GAP_MIL = 4.0


@dataclass
class PlanResult:
    kind: str
    target_ohm: float
    achieved_ohm: float
    width_mil: float
    height_mil: float
    er: float
    feasible: bool
    reasons: list[str]
    suggested_gap_mil: float

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "target_ohm": self.target_ohm,
                "achieved_ohm": round(self.achieved_ohm, 3),
                "width_mil": round(self.width_mil, 3),
                "height_mil": round(self.height_mil, 3), "er": self.er,
                "feasible": self.feasible, "reasons": self.reasons,
                "suggested_gap_mil": round(self.suggested_gap_mil, 3)}


def _bisect_width(eval_z, target: float, lo: float, hi: float,
                  tol_ohm: float = 0.05, max_iter: int = 80) -> float:
    """二分求根：Z0(w) 单调递减。lo/hi 为线宽(mm)。"""
    for _ in range(max_iter):
        mid = (lo + hi) / 2
        z = eval_z(mid)
        if abs(z - target) < tol_ohm:
            return mid
        if z > target:  # 阻抗过高 → 需加宽线
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def plan_microstrip(target_ohm: float, height_mm: float, er: float,
                    copper_oz: float = 1.0, *, min_width_mil: float = JLCPCB_MIN_WIDTH_MIL,
                    min_gap_mil: float = JLCPCB_MIN_GAP_MIL) -> PlanResult:
    """微带：反推满足目标阻抗的线宽。"""
    def z(w):
        return microstrip_z0(w, height_mm, er, copper_oz)[0]
    w = _bisect_width(z, target_ohm, height_mm * 0.05, height_mm * 8)
    achieved = z(w)
    width_mil = w * 39.37007874015748
    height_mil = height_mm * 39.37007874015748
    reasons = []
    if width_mil < min_width_mil:
        reasons.append(f"线宽 {width_mil:.2f}mil < 制造最小 {min_width_mil}mil（需换更薄介质/更低er）")
    gap = max(3 * height_mil, min_gap_mil)
    return PlanResult("microstrip", target_ohm, achieved, width_mil, height_mil, er,
                      not reasons, reasons, gap)


def plan_stripline(target_ohm: float, height_mm: float, er: float,
                   *, min_width_mil: float = JLCPCB_MIN_WIDTH_MIL,
                   min_gap_mil: float = JLCPCB_MIN_GAP_MIL) -> PlanResult:
    """对称带状线：IPC-2141 反解（有解析解，二分验证）。"""
    # 30π/(√er(0.441+u)) = Z → u = 30π/(Z√er) - 0.441
    u = 30 * math.pi / (target_ohm * math.sqrt(er)) - 0.441
    w = u * height_mm
    def z(x):
        return stripline_z0(x, height_mm, er)
    w = _bisect_width(z, target_ohm, max(1e-6, w * 0.5), max(w * 1.5, height_mm))
    achieved = z(w)
    width_mil = w * 39.37007874015748
    height_mil = height_mm * 39.37007874015748
    reasons = []
    if width_mil < min_width_mil:
        reasons.append(f"线宽 {width_mil:.2f}mil < 制造最小 {min_width_mil}mil")
    return PlanResult("stripline", target_ohm, achieved, width_mil, height_mil, er,
                      not reasons, reasons, max(3 * height_mil, min_gap_mil))


def plan_cpw(target_ohm: float, height_mm: float, er: float,
             *, min_width_mil: float = JLCPCB_MIN_WIDTH_MIL,
             min_gap_mil: float = JLCPCB_MIN_GAP_MIL,
             fixed_width_mil: float = 20.0) -> PlanResult:
    """接地 CPW：准静态阻抗只由 w/gap 比决定（与绝对尺寸无关）。

    因此反解对象是 gap（固定线宽），而非线宽本身。
    """
    w = fixed_width_mil / 39.37007874015748

    def z_by_gap(gap):
        return cpw_z0(w, gap, height_mm, er)[0]

    # gap 越大 → k 越小 → K(k)/K(kp) 变化 → Z0 增大；扫描找区间后二分
    lo, hi = w * 0.05, w * 20
    zlo, zhi = z_by_gap(lo), z_by_gap(hi)
    if not (min(zlo, zhi) <= target_ohm <= max(zlo, zhi)):
        achieved = zlo
        gap = lo
        reasons = [
            f"目标 {target_ohm}Ω 超出本 CPW 近似模型可达范围 [{min(zlo,zhi):.1f}, {max(zlo,zhi):.1f}]Ω",
            "局限：当前 cpw_z0 使用简化椭圆积分近似，未含有限基板高度/导体厚度修正",
        ]
        return PlanResult("cpw", target_ohm, achieved, fixed_width_mil,
                          height_mm * 39.37007874015748, er, False, reasons, 0.0)
    for _ in range(80):
        mid = (lo + hi) / 2
        z = z_by_gap(mid)
        if abs(z - target_ohm) < 0.05:
            break
        # 确定单调方向
        if (z < target_ohm) == (zhi > zlo):
            lo = mid
        else:
            hi = mid
    gap = (lo + hi) / 2
    achieved = z_by_gap(gap)
    gap_mil = gap * 39.37007874015748
    reasons = []
    if gap_mil < min_gap_mil:
        reasons.append(f"间隙 {gap_mil:.2f}mil < 制造最小 {min_gap_mil}mil")
    return PlanResult("cpw", target_ohm, achieved, fixed_width_mil,
                      height_mm * 39.37007874015748, er,
                      not reasons, reasons, gap_mil)


def impedance_plan(target_ohm: float, height_mm: float, er: float,
                   copper_oz: float = 1.0, **kwargs) -> dict[str, Any]:
    """规划总报告：三种走线类型的候选方案 + 推荐。"""
    plans = [
        plan_microstrip(target_ohm, height_mm, er, copper_oz, **kwargs),
        plan_stripline(target_ohm, height_mm, er, **kwargs),
        plan_cpw(target_ohm, height_mm, er, **kwargs),
    ]
    feasible = [p for p in plans if p.feasible]
    best = min(feasible, key=lambda p: abs(p.achieved_ohm - target_ohm)) if feasible else None
    return {
        "target_ohm": target_ohm,
        "stackup": {"height_mm": height_mm, "er": er, "copper_oz": copper_oz},
        "manufacturing_limits": {"min_width_mil": kwargs.get("min_width_mil", JLCPCB_MIN_WIDTH_MIL),
                                 "min_gap_mil": kwargs.get("min_gap_mil", JLCPCB_MIN_GAP_MIL)},
        "candidates": [p.to_dict() for p in plans],
        "recommended": best.to_dict() if best else None,
        "method": "numeric bisection on Hammerstad/IPC/CPW forward models; disclose no measured calibration",
    }
