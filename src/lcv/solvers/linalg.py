"""纯 Python 线性代数小工具：复数矩阵求逆（Gauss-Jordan）、线性方程组求解。

阶段 3 的 S 参数级联（ABCD 矩阵）与二维热传导有限差分共用。
规模限制：案例级（几十到几百节点），不做大规模稀疏优化——定位是签核前快速检查。
"""

from __future__ import annotations

from typing import Sequence

Complex = complex


def mat_mul(a: list[list[Complex]], b: list[list[Complex]]) -> list[list[Complex]]:
    n, m, p = len(a), len(b), len(b[0])
    return [[sum(a[i][k] * b[k][j] for k in range(m)) for j in range(p)] for i in range(n)]


def mat_inv(a: list[list[Complex]]) -> list[list[Complex]]:
    """Gauss-Jordan 求逆，返回新矩阵。奇异时抛 ValueError。"""
    n = len(a)
    aug = [[complex(a[i][j]) for j in range(n)] + [complex(1.0 if i == j else 0.0) for j in range(n)]
           for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-14:
            raise ValueError("singular matrix")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        pv = aug[col][col]
        aug[col] = [x / pv for x in aug[col]]
        for r in range(n):
            if r == col:
                continue
            f = aug[r][col]
            if f:
                aug[r] = [x - f * y for x, y in zip(aug[r], aug[col])]
    return [row[n:] for row in aug]


def solve_linear(a: list[list[float]], b: list[float], *, tol: float = 1e-12,
                 max_iter: int = 2000) -> list[float]:
    """Jacobi 迭代解对称正定线性方程组（热传导离散）。收敛保证：对角占优。"""
    n = len(a)
    x = [0.0] * n
    for _ in range(max_iter):
        x_new = []
        max_diff = 0.0
        for i in range(n):
            s = b[i] - sum(a[i][j] * x[j] for j in range(n) if j != i)
            v = s / a[i][i] if abs(a[i][i]) > 1e-15 else 0.0
            x_new.append(v)
            max_diff = max(max_diff, abs(v - x[i]))
        x = x_new
        if max_diff < tol:
            break
    return x


def complex_to_db20(z: Complex) -> float:
    """幅度转 dB。"""
    import math
    v = abs(z)
    return 20 * math.log10(v) if v > 0 else -200.0
