"""Lv.4 用 lcv 做设计核验：USB 差分对几何 + 载流温升 + 回流路径 + PDN + SI。

用法：
    PYTHONPATH=src python projects/lv4_ch340c_usb_ttl/scripts/14_lcv_check.py

D+/D- 差分对规则（本工程已建档，见 rules/design_rules.md）：
    线宽 0.254mm(10mil) / 差分间距 ≥0.1524mm(6mil) / 等长容差 ≤0.254mm(10mil)
    全速 USB(12Mbps, bit 83.3ns) 对阻抗不敏感，但差分对规则、等长、短桩必须成立。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from lcv.sdk import LcvProject  # noqa: E402
from lcv.solvers.pdn import Capacitor, pdn_report  # noqa: E402

REP = ROOT / "projects" / "lv4_ch340c_usb_ttl" / "reports"

# 设计电流（见 SELFCHECK.md）：CH340C 典型 12mA、峰值 30mA；3V3 对外供电按 100mA 预留
CURRENTS = {
    "VBUS_5V": 0.15,      # Type-C → ESD → 输入电容 / LDO / 跳线
    "VCC_CH340": 0.05,    # 跳线后 → CH340C / 指示灯
    "3V3": 0.10,          # LDO 输出 → 排针 / 跳线
    "V3": 0.005,          # CH340C 内部 3.3V 稳压输出脚，仅带 100nF
    "GND": 0.15,          # 单条短线承担全部回流（最坏情况）
    "TXD": 0.005,
    "RXD": 0.005,
    "USB_DP": 0.015,
    "USB_DN": 0.015,
}


# 差分对核查由 lcv 内核提供：src/lcv/solvers/diffpair.py::diff_pair_report
# （本关为真实需求新增的通用检查器，SDK / CLI / MCP 三形态均已接入）

p = LcvProject.load(REP / "graph.json")
graph = json.loads((REP / "graph.json").read_text(encoding="utf-8"))

out: dict = {"summary": p.summary()}
out["diff_pair"] = p.check(
    "diff-pair", pos_net="USB_DP", neg_net="USB_DN",
    skew_max_mm=0.254, spacing_min_mm=0.1524, max_vias=2)

out["impedance"] = p.check("impedance")
out["return_path"] = p.check("return-path")
out["thermal_typ"] = p.check("thermal", current_by_net=CURRENTS, ambient_c=25.0)
out["thermal_peak"] = p.check(
    "thermal", current_by_net={k: v * 2 for k, v in CURRENTS.items()}, ambient_c=60.0)
out["si_usb_dp"] = p.check("si", net="USB_DP", noise_v=0.02, include_crosstalk=False)

# PDN：3V3 轨（C2 10µF 输出 + C3 100nF 在 V3 脚）
caps = [
    Capacitor(name="C2", c=10e-6, esr=0.005, esl=0.6e-9),
    Capacitor(name="C3", c=100e-9, esr=0.01, esl=0.5e-9),
]
# 目标阻抗按本板实际工况：3.3V 轨、允许纹波 3%（99mV）、瞬态 0.1A → Z_target ≈ 0.99Ω
out["pdn_3v3"] = pdn_report(caps, voltage=3.3, ripple_pct=3.0, transient_current_a=0.1)
out["pdn_3v3"]["note"] = "Z_target = 3.3V*3%/0.1A ≈ 0.99Ω；本板 3V3 仅对外 100mA，非大电流数字轨"

(REP / "14_lcv_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

print(json.dumps({
    "diff_pair": {k: out["diff_pair"][k] for k in
                  ("skew_mm", "skew_ps", "min_spacing_mm", "coupled_length_mm", "verdict")},
    "DP": out["diff_pair"]["pos"], "DN": out["diff_pair"]["neg"],
    "thermal_typ": {"peak_c": out["thermal_typ"].get("peak_temperature_c"),
                    "bottlenecks": out["thermal_typ"].get("bottleneck_count")},
    "thermal_peak": {"bottlenecks": out["thermal_peak"].get("bottleneck_count")},
    "return_path_splits": out["return_path"]["summary"]["split_count"],
    "pdn": out["pdn_3v3"],
}, ensure_ascii=False, indent=1))
