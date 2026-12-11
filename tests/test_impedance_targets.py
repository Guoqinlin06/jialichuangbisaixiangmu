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


def test_cpw_elliptic_integral_agm_accuracy():
    """CPW 的 K(k) 必须与独立 AGM 算法一致（旧 bug 误差 >10%）。

    这是 2026-12-11 修复的核心：旧实现用 ln(4/sqrt(1-k²)) 近似（仅 k→1 成立）
    且误引用外层变量 kp，导致 CPW 数值偏差。现用 AGM 精确算法。
    """
    import math
    from lcv.solvers.impedance import cpw_z0

    # 独立基准：复合辛普森数值积分 ∫₀^{π/2} dθ/√(1-k²sin²θ)（与实现的 AGM 完全不同的算法）
    def K_quad(k):
        n = 2000
        h = (math.pi / 2) / n
        s = 0.0
        for i in range(n + 1):
            f = 1.0 / math.sqrt(max(1e-15, 1 - k * k * math.sin(i * h) ** 2))
            s += (1 if i in (0, n) else (4 if i % 2 else 2)) * f
        return s * h / 3

    w, h, er = 20 / 39.37, 1.6, 4.5
    for gap_mil in (1, 5, 20, 100):
        g = gap_mil / 39.37
        k = w / (w + 2 * g)
        kp = math.sqrt(1 - k * k)
        expect_er_eff = 1 + (er - 1) / 2 * K_quad(kp) / K_quad(k)
        z, got_er_eff = cpw_z0(w, g, h, er)
        assert abs(got_er_eff - expect_er_eff) < 1e-4, (gap_mil, got_er_eff, expect_er_eff)
        assert z > 0


def test_microstrip_50ohm_reachable():
    r = plan_microstrip(50.0, 1.6, 4.5)
    assert r.feasible
    assert abs(r.achieved_ohm - 50.0) < 0.5
    assert r.width_mil >= 0


def test_stripline_50ohm_reachable():
    r = plan_stripline(50.0, 1.6, 4.5)
    assert r.feasible
    assert abs(r.achieved_ohm - 50.0) < 0.5


def test_cpw_50ohm_reachable_but_manufacturing_limited():
    """修复椭圆积分 AGM 后，CPW 50Ω 物理可达（gap≈2mil），
    但因小于制造最小间隙(4mil)而 infeasible——真实制造约束，非模型假象。"""
    r = plan_cpw(50.0, 1.6, 4.5)
    assert not r.feasible
    assert abs(r.achieved_ohm - 50.0) < 0.5  # 数值上精确命中50Ω
    assert r.suggested_gap_mil < 4.0
    assert any("制造最小" in x for x in r.reasons), r.reasons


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
