"""EMI 辐射点估算回归：小环远场模型 + 两类辐射源。"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Net,
)
from lcv.solvers.emi import (  # noqa: E402
    emi_report, radiated_field_v_per_m, _loop_area_m2,
)


def _g():
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5)),
                         Layer(2, "GND", "plane", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("emi", st)
    g.nets = [Net("SW"), Net("SIG")]
    g.tracks = [Track("sw", "SW", 1, 0, 0, 1000, 0, 10),
                Track("sig", "SIG", 1, 0, 100, 1000, 100, 8)]
    return g


def test_radiated_field_scales():
    a = 1e-4  # 100 mm²
    e1 = radiated_field_v_per_m(a, 1e8, 0.1, 3.0)
    e2 = radiated_field_v_per_m(a, 1e8, 0.2, 3.0)   # 电流翻倍
    e3 = radiated_field_v_per_m(a, 2e8, 0.1, 3.0)   # 频率翻倍
    e4 = radiated_field_v_per_m(a, 1e8, 0.1, 10.0)  # 距离变远
    assert abs(e2 / e1 - 2) < 1e-6       # 与电流线性
    assert abs(e3 / e1 - 4) < 1e-6       # 与频率平方
    assert abs(e4 / e1 - 0.3) < 1e-6     # 与距离反比


def test_switching_node_radiator():
    r = emi_report(_g(), freq_hz=5e5, current_a=3.0)
    assert r["radiator_count"] == 1
    assert r["worst_radiator"]["net"] == "SW"
    assert r["worst_radiator"]["source"] == "switching_node"


def test_return_split_radiator():
    from lcv.solvers.returnpath import inject_split_fault
    g = _g()
    g = inject_split_fault(g, "SIG", "sig", (200, 100), (600, 100))
    r = emi_report(g, freq_hz=8e8, current_a=0.05)
    sources = {point["source"] for point in r["radiators"]}
    assert "return_path_split" in sources


def test_loop_area_positive():
    a = _loop_area_m2({"length_mil": 1000, "return_via_distance_mil": 200,
                       "nearest_return_via": "v1"})
    assert a > 0
    # 无回流过孔时保守估计仍为正
    a2 = _loop_area_m2({"length_mil": 1000, "return_via_distance_mil": 0,
                        "nearest_return_via": None})
    assert a2 > 0


def test_radiated_field_matches_standard_small_loop():
    """EMI 场强绝对值须符合标准小环远场公式（旧 bug 低估约 20 倍）。

    E = η0·β²·I·A/(4πr)，η0=120π，β=2πf/c。
    现有 test_radiated_field_scales 只测比例，系数错 20 倍照样通过。
    """
    import math
    from lcv.solvers.emi import radiated_field_v_per_m, C0
    A, f, I, r = 1e-4, 8e8, 0.05, 3.0
    eta0, beta = 120 * math.pi, 2 * math.pi * f / C0
    expected = eta0 * beta * beta * I * A / (4 * math.pi * r)
    got = radiated_field_v_per_m(A, f, I, r)
    assert abs(got - expected) < 1e-12, (got, expected)
    # 绝对量级 sanity：1cm²环/800MHz/50mA/3m 应约 14mV/m（旧式仅 0.7mV/m）
    assert 0.013 < got < 0.015
