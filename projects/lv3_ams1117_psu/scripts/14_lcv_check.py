"""Lv.3 用 lcv 做设计核验：载流/温升、回流路径、PDN。

用法：
    PYTHONPATH=src python projects/lv3_ams1117_psu/scripts/14_lcv_check.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from lcv.sdk import LcvProject  # noqa: E402

REP = ROOT / "projects" / "lv3_ams1117_psu" / "reports"

# 设计电流（见 SELFCHECK.md 功耗估算）：连续 0.6A，峰值 0.8A
CURRENTS = {
    "VIN_5V": 0.6,   # 排针 → SS34 阳极
    "VIN": 0.6,      # SS34 阴极 → LDO 输入 / 输入电容
    "3V3": 0.6,      # LDO 输出 → 输出电容 / 排针 / 指示灯
    "GND": 0.6,      # SMD 地焊盘 → 过孔（最坏：单条短线承担全部回流）
    "LED_A": 0.0039, # (3.3-2.0)/330
}

p = LcvProject.load(REP / "graph.json")
out: dict = {"summary": p.summary()}

out["thermal_0p6A"] = p.check("thermal", current_by_net=CURRENTS, ambient_c=25.0)
out["thermal_0p8A_peak"] = p.check(
    "thermal",
    current_by_net={k: (0.8 if k != "LED_A" else 0.0039) for k in CURRENTS},
    ambient_c=60.0,
)
out["return_path"] = p.check("return-path")

# PDN：输入 10µF + 输出 22µF（数据手册对稳定性的要求）
from lcv.solvers.pdn import Capacitor, pdn_report  # noqa: E402

caps = [
    Capacitor(name="C1", c=10e-6, esr=0.005, esl=0.6e-9),
    Capacitor(name="C2", c=22e-6, esr=0.005, esl=0.6e-9),
]
out["pdn"] = pdn_report(caps, voltage=3.3, transient_current_a=0.6)

(REP / "14_lcv_check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({
    "thermal_0p6A": {
        "bottleneck_count": out["thermal_0p6A"]["bottleneck_count"],
        "bottlenecks": out["thermal_0p6A"]["bottlenecks"],
        "peak_c": out["thermal_0p6A"]["peak_temperature_c"],
    },
    "thermal_0p8A_peak": {
        "bottleneck_count": out["thermal_0p8A_peak"]["bottleneck_count"],
        "bottlenecks": out["thermal_0p8A_peak"]["bottlenecks"],
    },
    "return_path_splits": out["return_path"]["summary"]["split_count"],
    "pdn": out["pdn"],
}, ensure_ascii=False, indent=1))
