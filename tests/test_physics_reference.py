"""求解器物理公式解析解交叉验证（审计守护）。

2026-12-11 审计：所有求解器测试原本只测"能跑通/结果一致"，不做独立数值核对，
导致 CPW 椭圆积分 bug（误差 >10%、误引用外层变量）长期未被发现。
本测试用与实现算法无关的解析解/数值积分作为独立基准，锁定物理正确性。
"""
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lcv.solvers.impedance import delay_ps_per_mm, cpw_z0, microstrip_z0  # noqa: E402
from lcv.solvers.pdn import capacitor_impedance, Capacitor, trace_resistance  # noqa: E402
from lcv.graph.model import mil_to_mm  # noqa: E402


def test_propagation_delay_against_c():
    """传播延时 = √er_eff / c，用光速定义独立核对。"""
    c = 299792458.0
    for er in (1.0, 2.25, 3.0, 4.5):
        expect = (1e-3 / c) * 1e12 * math.sqrt(er)  # ps/mm
        assert abs(delay_ps_per_mm(er) - expect) < 1e-9


def test_mil_to_mm_exact():
    assert abs(mil_to_mm(1000) - 25.4) < 1e-12
    assert abs(mil_to_mm(1) - 0.0254) < 1e-12


def test_cpw_er_eff_against_numerical_integral():
    """CPW 的 K(k) 必须用 AGM 精确算；用辛普森积分独立核对 er_eff。"""
    def K_quad(k):
        n = 1000
        h = (math.pi / 2) / n
        s = sum((1 if i in (0, n) else (4 if i % 2 else 2)) /
                math.sqrt(max(1e-15, 1 - k * k * math.sin(i * h) ** 2))
                for i in range(n + 1))
        return s * h / 3

    w, h, er = 20 / 39.37, 1.6, 4.5
    for gap_mil in (1, 10, 100):
        g = gap_mil / 39.37
        k = w / (w + 2 * g)
        kp = math.sqrt(1 - k * k)
        expect = 1 + (er - 1) / 2 * K_quad(kp) / K_quad(k)
        _, got = cpw_z0(w, g, h, er)
        assert abs(got - expect) < 1e-4, (gap_mil, got, expect)


def test_microstrip_z0_standard_reference():
    """50Ω 微带在 FR4/1.6mm 上线宽应约 3mm（工程常识参考区间）。"""
    z50, er_eff = microstrip_z0(3.0, 1.6, 4.5)
    assert 45 < z50 < 55, z50
    assert 3.0 < er_eff < 3.6, er_eff  # FR4 微带 er_eff 约 3.2-3.4


def test_pdn_capacitor_series_rlc():
    """单电容串联 RLC 阻抗实部=ESR，虚部=ωL-1/(ωC)。"""
    c = Capacitor("C", 100e-9, esr=0.01, esl=1e-9)
    f = 0.1  # GHz
    w = 2 * math.pi * f * 1e9
    z = capacitor_impedance(c, f)
    assert abs(z.real - 0.01) < 1e-6
    expect_imag = w * 1e-9 - 1 / (w * 100e-9)
    assert abs(z.imag - expect_imag) < 1e-6


def test_trace_resistance_analytical():
    """R = ρL/A：1oz铜(35µm) 宽1mm 长100mm → 49.257 mΩ。"""
    r = trace_resistance(100, 1, 35)
    expect = 1.724e-8 * 0.1 / (1e-3 * 35e-6)
    assert abs(r - expect) < 1e-9
    assert abs(r * 1000 - 49.257) < 0.01
