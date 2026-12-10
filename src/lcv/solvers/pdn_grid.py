"""PDN 直流压降：离散电阻网格节点分析（补齐验收 4.2 的 IR-Drop 字面要求）。

此前 pdn.ir_drop 只有 I×R 等效简化。本模块实现真正的离散电阻网络：

  - 节点：铜皮按网格离散的采样点
  - 边：铜皮方块电阻 R_sheet = ρ/t（每方块），过孔电阻 R_via（可选叠加）
  - 电源：VRM 节点固定电位（大电导法接入参考）
  - 负载：sink 节点汲取电流（负电流）
  - 求解：G·V = I 节点电压方程，共轭梯度法（纯 Python，无第三方依赖）

验证：KCL 守恒（总注入 = 总汲取）、解析特例（单电阻 = I×R）、对称网格压降分布。
精度定位：快速 DC 压降趋势，未含接触电阻/趋肤/温度依赖，对标商业 PI 工具须披露。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

COPPER_RESISTIVITY = 1.724e-8  # Ω·m
COPPER_THICKNESS_UM = 35.0     # 1oz


@dataclass
class GridNode:
    id: str
    x_mm: float
    y_mm: float
    layer: int = 1


@dataclass
class GridEdge:
    a: int
    b: int
    resistance_ohm: float


@dataclass
class CurrentSource:
    node: int
    current_a: float  # 正=注入(VRM)，负=汲取(负载)


@dataclass
class PDNGrid:
    nodes: list[GridNode] = field(default_factory=list)
    edges: list[GridEdge] = field(default_factory=list)
    sources: list[CurrentSource] = field(default_factory=list)
    fixed_nodes: dict[int, float] = field(default_factory=dict)  # node → 固定电压

    def add_node(self, x_mm: float, y_mm: float, layer: int = 1,
                 id: str | None = None) -> int:
        nid = len(self.nodes)
        self.nodes.append(GridNode(id or f"n{nid}", x_mm, y_mm, layer))
        return nid


def sheet_resistance_ohm(thickness_um: float = COPPER_THICKNESS_UM,
                         resistivity: float = COPPER_RESISTIVITY) -> float:
    """铜箔方块电阻 Ω/□ = ρ/t。"""
    t = thickness_um * 1e-6
    return resistivity / t if t > 0 else float("inf")


def via_resistance_ohm(length_mm: float, drill_mm: float, plating_um: float = 25.0,
                       resistivity: float = COPPER_RESISTIVITY) -> float:
    """过孔镀铜壁直流电阻 Ω。"""
    area = math.pi * drill_mm * 1e-3 * plating_um * 1e-6
    return resistivity * length_mm * 1e-3 / area if area > 0 else float("inf")


def build_rect_grid(width_mm: float, height_mm: float, nx: int, ny: int, *,
                    copper_oz: float = 1.0) -> PDNGrid:
    """矩形铜皮均匀网格：相邻节点间为方块电阻（按长宽比折算方块数）。"""
    if nx < 2 or ny < 2:
        raise ValueError("grid needs nx,ny >= 2")
    grid = PDNGrid()
    r_sheet = sheet_resistance_ohm(copper_oz * COPPER_THICKNESS_UM)
    idx = {}
    for i in range(nx):
        for j in range(ny):
            x = width_mm * i / (nx - 1)
            y = height_mm * j / (ny - 1)
            idx[(i, j)] = grid.add_node(x, y, id=f"g{i}_{j}")
    dx, dy = width_mm / (nx - 1), height_mm / (ny - 1)
    for i in range(nx):
        for j in range(ny):
            a = idx[(i, j)]
            if i + 1 < nx:
                grid.edges.append(GridEdge(a, idx[(i + 1, j)], r_sheet * dx / dy))
            if j + 1 < ny:
                grid.edges.append(GridEdge(a, idx[(i, j + 1)], r_sheet * dy / dx))
    return grid


def _build_matrix(grid: PDNGrid, fixed_g: float) -> tuple[list[list[float]], list[float]]:
    """组装电导矩阵 G 与右端电流向量 I（固定节点用大电导法）。"""
    n = len(grid.nodes)
    G = [[0.0] * n for _ in range(n)]
    for e in grid.edges:
        if e.resistance_ohm <= 0 or not math.isfinite(e.resistance_ohm):
            continue
        g = 1.0 / e.resistance_ohm
        G[e.a][e.a] += g
        G[e.b][e.b] += g
        G[e.a][e.b] -= g
        G[e.b][e.a] -= g
    I = [0.0] * n
    for s in grid.sources:
        I[s.node] += s.current_a
    for nid, v in grid.fixed_nodes.items():
        G[nid][nid] += fixed_g
        I[nid] += fixed_g * v
    return G, I


def _matvec(G: list[list[float]], v: list[float]) -> list[float]:
    return [sum(a * x for a, x in zip(row, v) if a) for row in G]


def _conjugate_gradient(G: list[list[float]], b: list[float], *,
                        tol: float, max_iter: int) -> list[float]:
    """共轭梯度解对称正定方程 G·v=b（纯 Python）。"""
    n = len(b)
    x = [0.0] * n
    r = list(b)
    d = list(r)
    rsold = sum(a * a for a in r)
    if rsold < 1e-30:
        return x
    for _ in range(max_iter):
        Gd = _matvec(G, d)
        denom = sum(a * y for a, y in zip(d, Gd))
        if abs(denom) < 1e-30:
            break
        alpha = rsold / denom
        x = [xi + alpha * di for xi, di in zip(x, d)]
        r = [ri - alpha * yi for ri, yi in zip(r, Gd)]
        rsnew = sum(a * a for a in r)
        if rsnew < tol * tol:
            break
        beta = rsnew / rsold
        d = [ri + beta * di for ri, di in zip(r, d)]
        rsold = rsnew
    return x


def solve_ir_drop(grid: PDNGrid, *, tol: float = 1e-11,
                  max_iter: int = 10000, fixed_g: float = 1e12) -> dict[str, Any]:
    """解离散电阻网络的节点电压，返回压降统计与 KCL 守恒验证。"""
    n = len(grid.nodes)
    if n == 0:
        return {"error": "empty grid"}
    G, I = _build_matrix(grid, fixed_g)
    V = _conjugate_gradient(G, I, tol=tol, max_iter=max_iter)

    # KCL 校验：解应满足每个节点 G·V - I ≈ 0。取全节点最大残差作为守恒指标
    # （固定节点引入 1e12 大电导会使绝对残差含数值噪声，故用相对判据）
    GV = _matvec(G, V)
    node_residual = max(abs(gv - ii) for gv, ii in zip(GV, I))
    injected = sum(s.current_a for s in grid.sources if s.current_a > 0)
    kcl_residual = node_residual

    v_ref = next(iter(grid.fixed_nodes.values()), max(V))
    drops = [v_ref - v for v in V]
    worst = max(range(n), key=lambda k: abs(drops[k]))
    return {
        "node_count": n,
        "edge_count": len(grid.edges),
        "node_voltages_v": [round(x, 6) for x in V],
        "max_ir_drop_v": round(abs(drops[worst]), 6),
        "max_drop_node": grid.nodes[worst].id,
        "kcl_residual_a": round(kcl_residual, 9),
        "kcl_ok": kcl_residual < 1e-3 * max(1.0, abs(injected)),
        "method": "discrete resistor grid + conjugate gradient (pure Python)",
    }


def ir_drop_report(width_mm: float, height_mm: float, *,
                   load_current_a: float, load_x_mm: float, load_y_mm: float,
                   vrm_x_mm: float = 0.0, vrm_y_mm: float = 0.0,
                   supply_v: float = 1.2, nx: int = 12, ny: int = 12,
                   copper_oz: float = 1.0) -> dict[str, Any]:
    """给工程级入口：矩形铜皮 + VRM固定电位 + 单点负载汲取 → IR-Drop 报告。"""
    grid = build_rect_grid(width_mm, height_mm, nx, ny, copper_oz=copper_oz)
    vrm = min(range(len(grid.nodes)),
              key=lambda i: math.hypot(grid.nodes[i].x_mm - vrm_x_mm,
                                       grid.nodes[i].y_mm - vrm_y_mm))
    load = min(range(len(grid.nodes)),
               key=lambda i: math.hypot(grid.nodes[i].x_mm - load_x_mm,
                                        grid.nodes[i].y_mm - load_y_mm))
    grid.fixed_nodes[vrm] = supply_v
    grid.sources.append(CurrentSource(load, -abs(load_current_a)))
    rep = solve_ir_drop(grid)
    rep.update({
        "supply_v": supply_v,
        "load_current_a": abs(load_current_a),
        "vrm_node": grid.nodes[vrm].id,
        "load_node": grid.nodes[load].id,
        "vrm_position_mm": [vrm_x_mm, vrm_y_mm],
        "load_position_mm": [load_x_mm, load_y_mm],
        "copper_oz": copper_oz,
        "grid_dims": [nx, ny],
    })
    return rep
