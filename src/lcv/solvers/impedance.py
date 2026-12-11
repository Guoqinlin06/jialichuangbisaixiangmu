"""叠层与阻抗联合求解（验收项 2.1）。

解析公式（纯 Python，无第三方依赖）：
- 微带线：Hammerstad–Jensen 公式，精度 ±3% 对 FR4 常用范围。
- 对称带状线：IPC-2141 公式。
- CPW（共面波导）：近似公式。

二维截面有限差分（可选）：用 numpy 求解拉普拉斯方程得到分布电容，
再换算阻抗，用于抽样校验解析公式。numpy 缺席时跳过并披露。

精度策略：先对标、再披露偏差。对标口径 = |工具值 − 基准| / 基准。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from ..graph.model import Layer, SemanticGraph, Stackup, mil_to_mm

EPS0 = 8.8541878128e-12  # F/m
MU0 = 4e-7 * math.pi


@dataclass
class ImpedanceResult:
    net: str
    layer: int
    kind: str                 # microstrip | stripline | cpw
    width_mil: float
    impedance_ohms: float
    er_eff: float
    delay_ps_per_mm: float
    method: str               # hammerstad | ipc2141 | fd2d
    fd_check_ohms: Optional[float] = None
    deviation_pct: Optional[float] = None  # 对基准（若提供）

    def to_dict(self) -> dict[str, Any]:
        return {
            "net": self.net, "layer": self.layer, "kind": self.kind,
            "width_mil": round(self.width_mil, 3),
            "impedance_ohms": round(self.impedance_ohms, 3),
            "er_eff": round(self.er_eff, 5),
            "delay_ps_per_mm": round(self.delay_ps_per_mm, 4),
            "method": self.method,
            "fd_check_ohms": round(self.fd_check_ohms, 3) if self.fd_check_ohms else None,
            "deviation_pct": round(self.deviation_pct, 3) if self.deviation_pct is not None else None,
        }


def microstrip_z0(width_mm: float, height_mm: float, er: float,
                  copper_oz: float = 1.0) -> tuple[float, float]:
    """Hammerstad–Jensen 微带特性阻抗与有效介电常数。

    width_mm: 线宽；height_mm: 线到参考平面的介质厚度；er: 介质相对介电常数。
    返回 (Z0 欧姆, er_eff)。
    """
    if width_mm <= 0 or height_mm <= 0 or er <= 0:
        raise ValueError("invalid microstrip geometry")
    u = width_mm / height_mm
    # Hammerstad 有效介电常数
    a = 1 + (1 / 40) * (1 - u) * (1 + 1 / er ** 0.5) ** 2 * math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) if u < 1 else 1.0
    er_eff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a)
    # Hammerstad 特性阻抗
    if u <= 1:
        z = 60 / math.sqrt(er_eff) * math.log(8 / u + u / 4)
    else:
        z = 120 * math.pi / (math.sqrt(er_eff) * (u + 1.393 + 0.667 * math.log(u + 1.444)))
    # 铜厚修正（Guide-line：铜厚使等效线宽略增）
    t_mm = copper_oz * 0.035  # 1oz ≈ 35µm
    if t_mm > 0:
        dw = (t_mm / math.pi) * math.log(1 + 4 * math.exp(-1) * (t_mm / height_mm) ** 2)
        u2 = (width_mm + dw) / height_mm
        if u2 <= 1:
            z2 = 60 / math.sqrt(er_eff) * math.log(8 / u2 + u2 / 4)
        else:
            z2 = 120 * math.pi / (math.sqrt(er_eff) * (u2 + 1.393 + 0.667 * math.log(u2 + 1.444)))
        z = z2
    return z, er_eff


def stripline_z0(width_mm: float, height_mm: float, er: float) -> float:
    """对称带状线 IPC-2141 近似。height_mm = 两参考平面间距。"""
    if width_mm <= 0 or height_mm <= 0:
        raise ValueError("invalid stripline geometry")
    u = width_mm / height_mm
    return 30 * math.pi / math.sqrt(er) / (0.441 + u)


def cpw_z0(width_mm: float, gap_mm: float, height_mm: float, er: float) -> tuple[float, float]:
    """共面波导近似（grounded CPW 忽略有限基板高度修正）。"""
    if width_mm <= 0 or gap_mm <= 0:
        raise ValueError("invalid cpw geometry")
    k = width_mm / (width_mm + 2 * gap_mm)
    kp = math.sqrt(1 - k * k)
    # 完整第一类椭圆积分 K(k)：AGM（算术-几何平均）算法，精度 ~1e-15。
    # 旧实现用 ln(4/sqrt(1-k²)) 近似，仅在 k→1 时成立，k 小时误差 >10%
    # 且误引用外层变量 kp；2026-12-11 数值积分交叉核对后修正。
    def K(kk: float) -> float:
        if kk <= 0 or kk >= 1:
            # k→1 时 K 发散；k=0 时 K=π/2
            return math.pi / 2 if kk <= 0 else 1e12
        a, b = 1.0, math.sqrt(1 - kk * kk)
        for _ in range(32):  # AGM 二次收敛，32 步远超双精度需求
            a, b = (a + b) / 2, math.sqrt(a * b)
        return math.pi / (2 * a)
    er_eff = 1 + (er - 1) / 2 * K(kp) / K(k)
    z = (30 * math.pi / math.sqrt(er_eff)) * K(kp) / K(k)
    return z, er_eff


def delay_ps_per_mm(er_eff: float) -> float:
    """每毫米传播延时（ps/mm）。光速 299792458 m/s。"""
    c_mm_per_ps = 0.299792458  # mm/ps
    return 1 / (c_mm_per_ps / math.sqrt(er_eff))


def fd2d_check(width_mm: float, height_mm: float, er: float,
               grid: int = 16) -> Optional[float]:
    """二维截面有限差分校验微带分布电容 → 阻抗（纯标准库实现）。

    用 Jacobi 迭代解截面 Laplace 场（复用 thermal 的稀疏求解器），对信号电极
    表面积分电荷得单位长度电容 C'[F/m]，再由 Z0=√er_eff/(C'·c) 得阻抗。
    这是抽样趋势校验而非主求解器，精度受网格离散化限制（已披露）。

    历史修正（2026-12-11）：旧实现依赖 numpy/scipy（缺席则从没运行），且
    Z0=1/(q·1e3·c·√er) 公式错误（多 1e3 因子 + √er 位置颠倒，差约 4500 倍）。
    用平行板解析解核对后改为纯标准库 + 正确公式。
    """
    from .thermal import _solve_laplace_with_sources

    if width_mm <= 0 or height_mm <= 0 or er <= 0 or grid < 8:
        return None
    nx, ny = grid, max(8, grid // 2)
    Lx, Ly = 6 * height_mm, 4 * height_mm
    dx, dy = Lx / nx, Ly / ny
    n = nx * ny
    A = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    mid = nx // 2
    half_w = max(1, int((width_mm / dx) / 2))

    def idx(i: int, j: int) -> int:
        return j * nx + i

    # 底行：中心信号电极 1V，其余地 0V（Dirichlet）
    for i in range(nx):
        k = idx(i, 0)
        A[k][k] = 1.0
        b[k] = 1.0 if abs(i - mid) <= half_w else 0.0
    # 内部节点 + 边界开放（Neumann：缺邻居不减该项）
    for j in range(1, ny):
        for i in range(nx):
            k = idx(i, j)
            diag = 0.0
            for ni, nj, coef in ((i - 1, j, 1 / dx ** 2), (i + 1, j, 1 / dx ** 2),
                                 (i, j - 1, 1 / dy ** 2), (i, j + 1, 1 / dy ** 2)):
                if not (0 <= ni < nx and 0 <= nj < ny):
                    continue
                if nj == 0:  # 底行 Dirichlet 已知值移到右端
                    b[k] += coef * (1.0 if abs(ni - mid) <= half_w else 0.0)
                else:
                    A[k][idx(ni, nj)] = -coef
                diag += coef
            A[k][k] = diag

    V = _solve_laplace_with_sources(A, b, tol=1e-8, max_iter=4000)
    # 电极电荷积分：σ=er·ε0·(1−V_above)/dy，Q=Σσ·dx。dx/dy 同为 mm 故比值无量纲，q 单位 F/m。
    q = 0.0
    for i in range(mid - half_w, mid + half_w + 1):
        if 0 <= i < nx:
            above = V[idx(i, 1)] if ny > 1 else 0.0
            q += er * EPS0 * (1.0 - above) / dy * dx
    if q <= 0:
        return None
    er_eff = (er + 1) / 2  # 共面截面有效介电常数近似（与微带同口径）
    z = math.sqrt(er_eff) / (q * 3e8)  # Z0 = √er_eff/(C'·c)，q=C'[F/m]
    return float(z) if 1 < z < 500 else None


def solve_net_impedance(graph: SemanticGraph, net: str, *,
                        reference_ohms: Optional[float] = None,
                        fd_check: bool = False) -> list[ImpedanceResult]:
    """对某网络的走线逐层求解阻抗。

    层叠映射：优先用最近 plane 层作为参考平面；介质厚度取信号层与参考平面间
    介质层厚度之和（mil → mm）。若层叠未提供足够信息，返回带披露的结果。
    """
    st = graph.stackup
    out: list[ImpedanceResult] = []
    tracks = graph.tracks_of_net(net)
    if not tracks:
        return out
    # 按 (layer, width) 归并，避免重复求解
    seen: set[tuple[int, float]] = set()
    for t in tracks:
        key = (t.layer, round(t.width, 4))
        if key in seen:
            continue
        seen.add(key)
        layer = st.layer_by_id(t.layer)
        if layer is None:
            continue
        plane = st.adjacent_plane(t.layer)
        er = 4.5
        # 从层叠中找相邻介质层的 er
        idx = next((i for i, L in enumerate(st.layers) if L.id == t.layer), None)
        if idx is not None:
            for L in st.layers[max(0, idx - 1): idx + 2]:
                if L.material:
                    er = L.material.er
                    break
        width_mm = mil_to_mm(t.width)
        if plane is not None:
            h_mil = 0.0
            a, b = sorted((idx, next(i for i, L in enumerate(st.layers) if L.id == plane.id)))
            for L in st.layers[a + 1:b]:
                if L.kind == "dielectric":
                    h_mil += L.thickness
            if h_mil <= 0:
                h_mil = 8.0  # 默认 8mil 介质厚度，披露
        else:
            h_mil = 8.0
        h_mm = mil_to_mm(h_mil)
        if layer.kind == "signal":
            kind = "microstrip" if t.layer in (1, 2) or plane is None else "stripline"
            if kind == "microstrip":
                z, er_eff = microstrip_z0(width_mm, h_mm, er, layer.copper_oz or 1.0)
            else:
                z = stripline_z0(width_mm, h_mm * 2, er)
                er_eff = er
        else:
            kind = "cpw"
            z, er_eff = cpw_z0(width_mm, width_mm * 0.5, h_mm, er)
        fd = fd2d_check(width_mm, h_mm, er) if (fd_check and kind == "microstrip") else None
        dev = abs(z - reference_ohms) / reference_ohms * 100 if reference_ohms else None
        out.append(ImpedanceResult(
            net=net, layer=t.layer, kind=kind, width_mil=t.width,
            impedance_ohms=z, er_eff=er_eff,
            delay_ps_per_mm=delay_ps_per_mm(er_eff),
            method="hammerstad" if kind == "microstrip" else "ipc2141",
            fd_check_ohms=fd,
            deviation_pct=dev,
        ))
    return out


def solve_stackup_report(graph: SemanticGraph, *, fd_check: bool = False) -> dict[str, Any]:
    """全板叠层阻抗报告：对每网络走线求解并披露偏差。"""
    ref = graph.stackup.reference_impedance_ohms
    results: list[dict[str, Any]] = []
    for net in graph.net_names():
        for r in solve_net_impedance(graph, net, reference_ohms=ref, fd_check=fd_check):
            results.append(r.to_dict())
    deviations = [r["deviation_pct"] for r in results if r["deviation_pct"] is not None]
    return {
        "results": results,
        "deviation_summary": {
            "max_pct": round(max(deviations), 3) if deviations else None,
            "mean_pct": round(sum(deviations) / len(deviations), 3) if deviations else None,
            "over_5pct": sum(1 for d in deviations if d > 5),
            "reference_source": "板厂叠层表" if ref else "未提供（披露：仅工具计算）",
        },
        "fd2d_available": any(r["fd_check_ohms"] is not None for r in results),
    }
