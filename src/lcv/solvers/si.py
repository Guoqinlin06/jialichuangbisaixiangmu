"""SI 通道分析（验收项 4.1）：S 参数级联 + 脉冲响应 + PRBS 统计眼图。

模型：把信号路径离散为若干传输线段（每段有 Z0、延时、损耗），用 ABCD
矩阵级联得到端到端通道；再转成 S 参数（S21 插入损耗）。脉冲响应由
S21 的频域采样做 IDFT 得到（纯 Python）；PRBS 序列卷积后叠加，
采样得到统计眼图（眼高/眼宽）。

精度定位：快速趋势分析，不是全波场求解器。对标口径：插损/眼图对商业
通道仿真工具披露偏差。
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Any, Optional

from ..graph.model import SemanticGraph, Track
from .impedance import delay_ps_per_mm, mil_to_mm
from .linalg import mat_mul

TWO_PI = 2 * math.pi


@dataclass
class Segment:
    """传输线段：特性阻抗、延时、单位长度损耗。"""
    z0: float
    delay_ps: float
    loss_per_mm: float = 0.0  # dB/mm（近似）
    length_mm: float = 0.0

    def abcd(self, freq_ghz: float) -> list[list[complex]]:
        """ABCD 矩阵（传输线）。γL 含衰减与相位。"""
        w = TWO_PI * freq_ghz * 1e9
        phase = w * self.delay_ps * 1e-12
        alpha = self.loss_per_mm * self.length_mm * math.log(10) / 20  # dB→Np
        gamma_l = complex(alpha, phase)
        z = complex(self.z0, 0)
        y = 1 / z
        return [[cmath.cosh(gamma_l), z * cmath.sinh(gamma_l)],
                [y * cmath.sinh(gamma_l), cmath.cosh(gamma_l)]]


def cascade(segments: list[Segment], freq_ghz: float) -> list[list[complex]]:
    """级联 ABCD：从单位矩阵左乘各段。"""
    m = [[complex(1), complex(0)], [complex(0), complex(1)]]
    for seg in segments:
        m = mat_mul(m, seg.abcd(freq_ghz))
    return m


def abcd_to_s21(abcd: list[list[complex]], z0: float = 50.0) -> complex:
    """ABCD → S21（端口参考阻抗 z0）。"""
    a, b = abcd[0]
    c, d = abcd[1]
    den = a + b / z0 + c * z0 + d
    return 2 / den if abs(den) > 1e-12 else complex(0)


def sweep_s21(segments: list[Segment], fmin_ghz: float = 0.1,
              fmax_ghz: float = 10.0, points: int = 64) -> tuple[list[float], list[complex]]:
    """扫频得到 S21。"""
    freqs, s21 = [], []
    for k in range(points):
        f = fmin_ghz + (fmax_ghz - fmin_ghz) * k / (points - 1)
        freqs.append(f)
        s21.append(abcd_to_s21(cascade(segments, f)))
    return freqs, s21


def idft(s21: list[complex]) -> list[float]:
    """S21 → 脉冲响应（实部，归一化）。"""
    n = len(s21)
    h = []
    for k in range(n):
        s = 0.0
        for i in range(n):
            ang = TWO_PI * i * k / n
            s += (s21[i] * complex(math.cos(ang), math.sin(ang))).real
        h.append(s / n)
    return h


def prbs7(length: int, seed: int = 0x41) -> list[int]:
    """PRBS7 伪随机序列（0/1）。"""
    lfsr = seed & 0x7F
    out = []
    for _ in range(length):
        bit = (lfsr >> 6) & 1
        out.append(bit)
        new_bit = ((lfsr >> 6) ^ (lfsr >> 5)) & 1
        lfsr = ((lfsr << 1) & 0x7F) | new_bit
    return out


def eye_diagram(h: list[float], bits: list[int], samples_per_bit: int = 8,
                ui_ps: float = 100.0) -> dict[str, Any]:
    """统计眼图：卷积脉冲响应后按 UI 折叠，估计眼高/眼宽。"""
    # 上采样 + 卷积
    tx = []
    for b in bits:
        level = 1.0 if b else -1.0
        tx.extend([level] * samples_per_bit)
    # 线性卷积（截断到 tx 长度）
    y = [0.0] * len(tx)
    for i, v in enumerate(tx):
        for k, hh in enumerate(h):
            if i + k < len(y):
                y[i + k] += v * hh
    # 折叠眼图（去掉前若干个 UI 的瞬态）
    skip = min(4 * samples_per_bit, len(y) // 4)
    t = y[skip:]
    n_ui = len(t) // samples_per_bit
    folds = [t[i * samples_per_bit:(i + 1) * samples_per_bit]
             for i in range(n_ui) if len(t[i * samples_per_bit:(i + 1) * samples_per_bit]) == samples_per_bit]
    if not folds:
        return {"eye_height": 0.0, "eye_width_ui": 0.0, "sample_count": 0}
    # 每采样点取 min/max → 各时刻开口，眼高取最大开口
    lo = [min(f[j] for f in folds) for j in range(samples_per_bit)]
    hi = [max(f[j] for f in folds) for j in range(samples_per_bit)]
    openings = [hi[j] - lo[j] for j in range(samples_per_bit)]
    eye_height = max(openings)
    # 眼宽：开口 ≥ 眼高 50% 的采样点占比（开口闭合处即抖动交叉点）
    threshold = eye_height * 0.5 if eye_height > 0 else 0
    open_points = sum(1 for o in openings if o >= threshold)
    eye_width_ui = open_points / samples_per_bit if samples_per_bit else 0.0
    return {
        "eye_height": round(eye_height, 5),
        "eye_width_ui": round(eye_width_ui, 4),
        "eye_width_ps": round(eye_width_ui * ui_ps, 3),
        "sample_count": n_ui,
    }


def build_segments_from_graph(graph: SemanticGraph, net: str, *,
                              z0: float = 50.0, er_eff: float = 3.0,
                              loss_per_mm: float = 0.02) -> list[Segment]:
    """从语义图的走线构造通道段（按走线长度与延时）。"""
    tracks = sorted(graph.tracks_of_net(net), key=lambda t: t.id)
    segs = []
    for t in tracks:
        length_mm = mil_to_mm(t.length())
        segs.append(Segment(
            z0=z0, delay_ps=delay_ps_per_mm(er_eff) * length_mm,
            loss_per_mm=loss_per_mm, length_mm=length_mm,
        ))
    return segs


def si_report(graph: SemanticGraph, net: str, *, before: bool = True,
              z0: float = 50.0) -> dict[str, Any]:
    """SI 报告：S21 插损 + 眼图（优化前后由调用方分别构造图）。"""
    segs = build_segments_from_graph(graph, net, z0=z0)
    if not segs:
        return {"net": net, "error": "no tracks"}
    freqs, s21 = sweep_s21(segs)
    insert_loss = [20 * math.log10(abs(s)) if abs(s) > 0 else -200 for s in s21]
    h = idft(s21)
    eye = eye_diagram(h, prbs7(256))
    return {
        "net": net,
        "segment_count": len(segs),
        "total_length_mm": round(sum(s.length_mm for s in segs), 3),
        "insertion_loss_db": {
            "at_1ghz": round(insert_loss[len(insert_loss) // 8], 3),
            "at_5ghz": round(insert_loss[len(insert_loss) // 2], 3),
            "at_10ghz": round(insert_loss[-1], 3),
        },
        "s21_magnitude": [round(abs(s), 5) for s in s21[::8]],
        "frequencies_ghz": [round(f, 3) for f in freqs[::8]],
        "eye": eye,
        "method": "ABCD cascade + IDFT + PRBS7 (fast trend, disclose vs commercial)",
    }
