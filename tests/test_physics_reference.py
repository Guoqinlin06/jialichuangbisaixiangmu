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


def test_abcd_reciprocity_invariant():
    """无源互易传输线的 ABCD 矩阵必须 det=AD-BC=1（物理不变量）。"""
    from lcv.solvers.si import Segment, cascade
    segs = [Segment(50, 100, 0.01, 10), Segment(75, 50, 0.02, 5),
            Segment(50, 30, 0.0, 3)]
    for f in (0.1, 1.0, 5.0, 10.0):
        a, b = cascade(segs, f)[0]
        c, d = cascade(segs, f)[1]
        det = a * d - b * c
        assert abs(det - 1) < 1e-9, (f, det)


def test_s21_passivity_and_matched_line():
    """无源网络 |S21|≤1；匹配传输线的 S21 幅度/相位符合解析解。"""
    import cmath
    from lcv.solvers.si import Segment, cascade, abcd_to_s21
    segs = [Segment(50, 100, 0.01, 10), Segment(75, 50, 0.02, 5)]
    for i in range(50):
        f = 0.01 + i * 0.1
        assert abs(abcd_to_s21(cascade(segs, f))) <= 1.0 + 1e-9
    # 匹配 50Ω 线：S21 = e^{-αL} · e^{-jωτ}
    seg = Segment(50, 100, 0.01, 10)
    s = abcd_to_s21(cascade([seg], 1.0))
    alpha = 0.01 * 10 * math.log(10) / 20
    assert abs(abs(s) - math.exp(-alpha)) < 1e-9
    assert abs(cmath.phase(s) - (-2 * math.pi * 1e9 * 100e-12)) < 1e-9


def test_jacobi_matches_gaussian_elimination():
    """热传导 Jacobi 迭代解必须与独立高斯消元一致（稳态线性系统）。"""
    from lcv.solvers.thermal import _solve_laplace_with_sources
    grid, n = 5, 25
    a = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for i in range(n):
        r, c = divmod(i, grid)
        if r in (0, grid - 1) or c in (0, grid - 1):
            a[i][i] = 1.0
        else:
            a[i][i] = 4.0
            for j, ok in [(i-1, c>0), (i+1, c<grid-1),
                          (i-grid, r>0), (i+grid, r<grid-1)]:
                if ok:
                    a[i][j] = -1.0
    b[12] = 1.0  # 中心热源
    x = _solve_laplace_with_sources(a, b, tol=1e-10, max_iter=10000)
    # 独立高斯消元
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for j in range(i + 1, n):
            f = m[j][i] / m[i][i]
            for k in range(i, n + 1):
                m[j][k] -= f * m[i][k]
    y = [0.0] * n
    for i in reversed(range(n)):
        y[i] = (m[i][n] - sum(m[i][j] * y[j] for j in range(i+1, n))) / m[i][i]
    assert max(abs(xi - yi) for xi, yi in zip(x, y)) < 1e-6


def test_ir_drop_single_resistor_analytical():
    """IR-Drop 单电阻网络：V_load = V_source - I·R（基尔霍夫解析解）。"""
    from lcv.solvers.pdn_grid import PDNGrid, GridEdge, CurrentSource, solve_ir_drop
    g = PDNGrid()
    n0 = g.add_node(0, 0)
    n1 = g.add_node(1, 0)
    g.edges.append(GridEdge(n0, n1, 0.1))
    g.fixed_nodes[n0] = 1.2
    g.sources.append(CurrentSource(n1, -1.0))
    r = solve_ir_drop(g)
    assert abs(r["node_voltages_v"][0] - 1.2) < 1e-6
    assert abs(r["node_voltages_v"][1] - 1.1) < 1e-6  # 1.2 - 1A×0.1Ω
    assert abs(r["max_ir_drop_v"] - 0.1) < 1e-6
    assert r["kcl_ok"]


def test_linalg_core_invariants():
    """线性代数基础函数不变量：A·A⁻¹=I、奇异抛错、线性解残差为零。"""
    from lcv.solvers.linalg import mat_inv, mat_mul, solve_linear, complex_to_db20
    A = [[complex(2, 1), complex(1, 0)], [complex(1, 0), complex(3, -1)]]
    I = mat_mul(A, mat_inv(A))
    assert all(abs(I[i][j] - (1 if i == j else 0)) < 1e-9 for i in range(2) for j in range(2))
    try:
        mat_inv([[1, 2], [2, 4]])
    except ValueError:
        pass
    else:
        raise AssertionError("奇异矩阵未抛 ValueError")
    x = solve_linear([[4, 1], [1, 4]], [8, 5])
    assert abs(4 * x[0] + x[1] - 8) < 1e-9
    assert abs(x[0] + 4 * x[1] - 5) < 1e-9
    assert abs(complex_to_db20(1 + 0j)) < 1e-9
    assert complex_to_db20(0j) == -200.0


def test_mm_mil_roundtrip():
    """单位换算：mm↔mil 往返一致。"""
    from lcv.graph.model import mm_to_mil, mil_to_mm
    for v in (0.0254, 1.0, 1.6, 25.4):
        assert abs(mil_to_mm(mm_to_mil(v)) - v) < 1e-9


def test_fd2d_graceful_degradation():
    """fd2d 可选校验：numpy/scipy 缺席时须返回 None 而非崩溃（降级契约）。"""
    from lcv.solvers.impedance import fd2d_check
    r = fd2d_check(1.0, 1.6, 4.5)
    assert r is None or isinstance(r, float)
    if r is not None:
        assert 0 < r < 500  # 若启用，结果须在合理阻抗范围


def test_impedance_formulas_reject_degenerate_geometry():
    """阻抗公式对零/退化几何须显式拒绝（ValueError），不得返回 inf/nan 或除零崩溃。"""
    from lcv.solvers.impedance import microstrip_z0, stripline_z0, cpw_z0
    cases = [
        ("microstrip 零介质高度", lambda: microstrip_z0(1.0, 0.0, 4.5, 1.0)),
        ("microstrip 零线宽", lambda: microstrip_z0(0.0, 1.6, 4.5, 1.0)),
        ("stripline 零线宽", lambda: stripline_z0(0.0, 1.6, 4.5)),
        ("cpw 零线宽零间隙", lambda: cpw_z0(0.0, 0.0, 1.6, 4.5)),
    ]
    for name, fn in cases:
        try:
            result = fn()
        except ValueError:
            continue  # 期望：显式拒绝
        except Exception as e:
            raise AssertionError(f"{name} 抛了非ValueError: {type(e).__name__}") from e
        raise AssertionError(f"{name} 未拒绝，返回 {result}")
