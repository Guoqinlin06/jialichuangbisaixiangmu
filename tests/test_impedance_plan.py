"""阻抗规划反解回归（验收 2.1 规划求解）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.solvers.impedance import microstrip_z0, stripline_z0  # noqa: E402
from lcv.solvers.impedance_plan import (  # noqa: E402
    plan_microstrip, plan_stripline, impedance_plan,
)


def test_microstrip_roundtrip():
    for target, h, er in ((50, 0.2, 4.5), (75, 0.4, 4.0), (90, 0.8, 3.6)):
        p = plan_microstrip(target, h, er)
        assert abs(p.achieved_ohm - target) < 0.2
        # 正解验证
        z, _ = microstrip_z0(p.width_mil / 39.37007874015748, h, er)
        assert abs(z - target) < 0.2


def test_stripline_roundtrip():
    p = plan_stripline(50, 1.0, 4.5)
    assert abs(p.achieved_ohm - 50) < 0.2
    z = stripline_z0(p.width_mil / 39.37007874015748, 1.0, 4.5)
    assert abs(z - 50) < 0.2


def test_manufacturing_limit_flag():
    # 薄介质 + 高 er → 50Ω 需极细线
    p = plan_microstrip(50, 0.1, 10.0)
    assert not p.feasible or p.width_mil >= 4.0
    if not p.feasible:
        assert any("制造最小" in r for r in p.reasons)


def test_plan_report_structure():
    r = impedance_plan(50, 0.2, 4.5, min_width_mil=4.0)
    assert len(r["candidates"]) == 3
    assert r["recommended"] is not None
    assert r["recommended"]["kind"] == "microstrip"
    assert "no measured calibration" in r["method"]


def test_cpw_limitation_disclosed():
    r = impedance_plan(50, 1.6, 4.5)
    cpw = next(c for c in r["candidates"] if c["kind"] == "cpw")
    if not cpw["feasible"]:
        # 2026-12-11 修复椭圆积分 bug 后，CPW 50Ω 物理可达（gap≈2mil），
        # 不可行原因是真实制造约束（gap < 最小4mil），而非模型近似限制。
        assert any("制造最小" in reason for reason in cpw["reasons"]), cpw["reasons"]
