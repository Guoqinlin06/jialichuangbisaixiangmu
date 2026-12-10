"""阻抗规划能力边界回归（立项 2.1）。

锁定"50Ω 标准目标"的可达性真相：微带/带状线精确可达，CPW 简化模型
下限约 56.8Ω 不可达（如实披露，不硬凑假解）。评审实测 50Ω 时的权威答复。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.solvers.impedance_plan import (  # noqa: E402
    plan_microstrip, plan_stripline, plan_cpw, impedance_plan,
)


def test_microstrip_50ohm_reachable():
    r = plan_microstrip(50.0, 1.6, 4.5)
    assert r.feasible
    assert abs(r.achieved_ohm - 50.0) < 0.5
    assert r.width_mil >= 0


def test_stripline_50ohm_reachable():
    r = plan_stripline(50.0, 1.6, 4.5)
    assert r.feasible
    assert abs(r.achieved_ohm - 50.0) < 0.5


def test_cpw_50ohm_honestly_infeasible():
    """CPW 简化模型下限 ~56.8Ω；不可达时明确 infeasible，不伪造解。"""
    r = plan_cpw(50.0, 1.6, 4.5)
    assert not r.feasible
    assert r.achieved_ohm > 50.0
    assert any("超出" in x or "局限" in x for x in r.reasons)


def test_plan_recommends_feasible_when_cpw_fails():
    """CPW 不可达时总报告仍推荐可行的微带/带状线。"""
    rep = impedance_plan(50.0, 1.6, 4.5)
    assert rep["recommended"] is not None
    assert rep["recommended"]["kind"] in ("microstrip", "stripline")
    assert abs(rep["recommended"]["achieved_ohm"] - 50.0) < 0.5


def test_75ohm_microstrip_reachable():
    """另一常见目标 75Ω 也可达。"""
    r = plan_microstrip(75.0, 1.6, 4.5)
    assert r.feasible
    assert abs(r.achieved_ohm - 75.0) < 0.5
