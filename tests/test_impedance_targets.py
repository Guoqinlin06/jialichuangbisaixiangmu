"""阻抗规划能力边界回归（立项 2.1）。

锁定"50Ω 标准目标"的可达性真相：微带/带状线/CPW 精确可达（CPW 椭圆积分
bug 修复后，50Ω 需 gap≈2mil，受制造最小间隙约束故标 infeasible）。
另含阶段二 fd2d 二维截面校验（纯标准库）的解析解守护。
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


def test_fd2d_charge_integration_matches_parallel_plate():
    """阶段二 fd2d 电荷积分单位链须符合平行板解析解（误差<5%）。

    EPS0 单位 F/m，网格 dx/dy 同为 mm 故比值无量纲 → q 单位 F/m。
    旧实现误用 1/(q·1e3·c·√er) 差约 4500 倍，此测试锁定正确单位链。
    """
    import math
    from lcv.solvers.thermal import _solve_laplace_with_sources
    from lcv.solvers.impedance import EPS0

    er, w_mm, h_mm = 4.5, 1.6, 0.8
    nx = ny = 40
    dx, dy = w_mm / nx, h_mm / ny
    n = nx * ny
    A = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    idx = lambda i, j: j * nx + i
    for i in range(nx):  # 底行整行电极 1V
        k = idx(i, 0); A[k][k] = 1.0; b[k] = 1.0
    for j in range(1, ny):
        for i in range(nx):
            k = idx(i, j); diag = 0.0
            for ni, nj, coef in ((i-1, j, 1/dx**2), (i+1, j, 1/dx**2),
                                 (i, j-1, 1/dy**2), (i, j+1, 1/dy**2)):
                if 0 <= ni < nx and 0 <= nj < ny:
                    if nj == 0: b[k] += coef
                    elif nj == ny: continue
                    else: A[k][idx(ni, nj)] = -coef
                    diag += coef if nj != ny else 0.0
            A[k][k] = diag
    for i in range(nx):  # 顶行地 0V
        k = idx(i, ny-1); A[k] = [0.0]*n; A[k][k] = 1.0; b[k] = 0.0
    V = _solve_laplace_with_sources(A, b, tol=1e-9, max_iter=8000)
    q_num = sum(er * EPS0 * (1.0 - V[idx(i, 1)]) / dy * dx for i in range(nx))
    q_exact = er * EPS0 * (w_mm / h_mm)  # 平行板 C'=er·eps0·w/h, 均为mm故比值无量纲
    assert abs(q_num - q_exact) / q_exact < 0.05, (q_num, q_exact)


def test_fd2d_check_trend_and_determinism():
    """阶段二 fd2d 校验：可用（非None）+ 线宽越大阻抗越低 + 确定性。"""
    from lcv.solvers.impedance import fd2d_check
    narrow = fd2d_check(0.508, 1.6, 4.5, grid=16)
    wide = fd2d_check(3.33, 1.6, 4.5, grid=16)
    assert narrow is not None and wide is not None
    assert 1 < narrow < 500 and 1 < wide < 500
    assert wide < narrow, (narrow, wide)  # 线宽增大→电容增大→阻抗降低
    assert fd2d_check(0.508, 1.6, 4.5, grid=16) == narrow  # 确定性
