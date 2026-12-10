"""PDN 分析（验收项 4.2）：目标阻抗 + IR-Drop + 谐振峰定位。

模型：电源分配网络简化为 电感（平面/过孔 ESL）与多个去耦电容（ESR/ESL/C）
并联，频域扫频求阻抗曲线；目标阻抗 Ztarget = 纹波容差 / 瞬态电流。
IR-Drop：铜皮/过孔离散电阻网格（简化为等效电阻 × 电流）估算压降。

精度定位：快速定位谐振风险与去耦缺口，对标商业 PI 工具披露偏差。
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from typing import Any

TWO_PI = 2 * math.pi


@dataclass
class Capacitor:
    """去耦电容：容值 F、等效串联电阻 Ω、等效串联电感 H。"""
    name: str
    c: float
    esr: float = 0.01
    esl: float = 1e-9


def capacitor_impedance(cap: Capacitor, freq_ghz: float) -> complex:
    w = TWO_PI * freq_ghz * 1e9
    return complex(cap.esr, w * cap.esl - 1 / (w * cap.c))


def pdn_impedance(caps: list[Capacitor], plane_esl: float, plane_esr: float,
                  freq_ghz: float) -> complex:
    """PDN 输入阻抗：平面电感串联 (ESR + 并联电容网络)。"""
    w = TWO_PI * freq_ghz * 1e9
    z_plane = complex(plane_esr, w * plane_esl)
    y_caps = sum(1 / capacitor_impedance(c, freq_ghz) for c in caps) if caps else 0
    z_caps = 1 / y_caps if y_caps else complex(1e6, 0)
    return z_plane + z_caps


def sweep_impedance(caps: list[Capacitor], plane_esl: float = 2e-9,
                    plane_esr: float = 0.005, fmin_mhz: float = 1.0,
                    fmax_mhz: float = 2000.0, points: int = 200) -> tuple[list[float], list[float]]:
    freqs, zs = [], []
    for k in range(points):
        f = fmin_mhz * (fmax_mhz / fmin_mhz) ** (k / (points - 1))  # 对数扫频
        freqs.append(f)
        zs.append(abs(pdn_impedance(caps, plane_esl, plane_esr, f / 1000)))
    return freqs, zs


def find_resonance(freqs: list[float], zs: list[float], top_n: int = 3) -> list[dict[str, Any]]:
    """找阻抗谱的局部峰（谐振峰）。"""
    peaks = []
    for i in range(1, len(zs) - 1):
        if zs[i] > zs[i - 1] and zs[i] >= zs[i + 1]:
            peaks.append({"freq_mhz": round(freqs[i], 2), "impedance_ohm": round(zs[i], 4)})
    peaks.sort(key=lambda p: p["impedance_ohm"], reverse=True)
    return peaks[:top_n]


def ir_drop(current_a: float, resistance_ohm: float) -> float:
    """简化 IR-Drop = I × R。"""
    return current_a * resistance_ohm


def trace_resistance(length_mm: float, width_mm: float, thickness_um: float = 35.0,
                     resistivity: float = 1.724e-8) -> float:
    """铜走线直流电阻 Ω。"""
    area_m2 = width_mm * 1e-3 * thickness_um * 1e-6
    if area_m2 <= 0:
        return float("inf")
    return resistivity * length_mm * 1e-3 / area_m2


def via_resistance(length_mm: float, drill_mm: float, plating_um: float = 25.0,
                   resistivity: float = 1.724e-8) -> float:
    """过孔直流电阻 Ω（镀铜壁）。"""
    area_m2 = math.pi * drill_mm * 1e-3 * plating_um * 1e-6
    if area_m2 <= 0:
        return float("inf")
    return resistivity * length_mm * 1e-3 / area_m2


def pdn_report(caps: list[Capacitor], *, voltage: float = 1.2, ripple_pct: float = 5.0,
               transient_current_a: float = 2.0, plane_esl: float = 2e-9,
               plane_esr: float = 0.005,
               ir_drop_grid: dict[str, Any] | None = None) -> dict[str, Any]:
    """PDN 报告：目标阻抗、谐振峰、超限频段、去耦重排前后对照。"""
    z_target = (voltage * ripple_pct / 100) / transient_current_a
    freqs, zs = sweep_impedance(caps, plane_esl, plane_esr)
    peaks = find_resonance(freqs, zs)
    over = [(round(f, 2), round(z, 4)) for f, z in zip(freqs, zs) if z > z_target]
    return {
        "z_target_ohm": round(z_target, 5),
        "ir_drop": ir_drop_grid or {
            "max_ir_drop_v": None,
            "note": "未提供离散网格参数；简化 IR-Drop = I×R 见 ir_drop()",
        },
        "resonance_peaks": peaks,
        "max_impedance_ohm": round(max(zs), 4),
        "over_target_bands": over[:10],
        "over_target_count": len(over),
        "capacitor_count": len(caps),
        "freq_range_mhz": [freqs[0], freqs[-1]],
        "method": "lumped RLC + log sweep (disclose vs commercial PI)",
    }


def dedupe_recommendation(caps: list[Capacitor], z_target: float) -> list[str]:
    """去耦重排建议：按谐振峰给出增补电容值（简化启发式）。"""
    recs = []
    existing_c = sorted(c.c for c in caps)
    if not any(c >= 10e-6 for c in existing_c):
        recs.append("补 10uF  bulk 电容抑制低频谐振")
    if not any(100e-9 <= c <= 1e-6 for c in existing_c):
        recs.append("补 100nF 中频去耦")
    if not any(c <= 10e-9 for c in existing_c):
        recs.append("补 1nF 高频去耦（低 ESL）")
    if len(caps) < 3:
        recs.append("增加去耦电容数量以分散谐振峰")
    return recs
