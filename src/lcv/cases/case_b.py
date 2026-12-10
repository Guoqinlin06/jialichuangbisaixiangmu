"""案例 B：大电流电源板，可复现地注入铜皮瓶颈与去耦缺失。

对齐阶段执行计划案例 B 规格：
  - 含大电流铜皮的电源板（VCC 3.3V / 3A）。
  - 注入：① 铜皮瓶颈（一条 5mil 走线承载 3A）；② 去耦缺失（只有 1 颗 bulk）。
  - 基准：热像/热电偶实测、商业 PI 工具（本仓库无实测数据，披露为工具趋势值）。
  - 指标：温升下降值 + 热点、PDN 谐振峰位置/幅度前后对比。

进阶验收覆盖：4.1 SI（电源轨噪声通道）/4.2 PDN /5.1 电热 /5.2 版图优化。
案例 D（ECO 回滚）由 solvers/eco.py 单独复现。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lcv.graph.model import (  # noqa: E402
    Layer, Material, Net, Pour, SemanticGraph, Stackup, Track, Via, Component, Pin,
)
from lcv.solvers.pdn import Capacitor  # noqa: E402


CURRENT_BY_NET = {"VCC": 3.0}


def build_case_b(*, faults: bool = True) -> SemanticGraph:
    st = Stackup(layers=[
        Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5), 2.0),
        Layer(2, "PWR", "plane", 1.4, Material("FR4", 4.5), 2.0),
        Layer(3, "L3", "signal", 1.4, Material("FR4", 4.5), 1.0),
        Layer(4, "GND", "plane", 1.4, Material("FR4", 4.5), 1.0),
    ], board_thickness_mm=1.6)
    g = SemanticGraph("caseB-Power", st, source="synth")
    g.nets = [Net("VCC"), Net("GND"), Net("SW"), Net("FB")]
    g.components = [Component("U1", "QFN", "Buck Converter", 500, 500)]
    # 电源路径：宽铜皮主干 + 若干输出走线
    g.tracks = [
        Track("vcc_main", "VCC", 1, 200, 300, 3000, 300, 40 if not faults else 5),
        Track("vcc_out1", "VCC", 1, 3000, 300, 3600, 300, 30),
        Track("gnd_ret", "GND", 1, 200, 500, 2000, 500, 30),
        Track("sw_node", "SW", 1, 600, 700, 1200, 700, 20),
        Track("fb_sense", "FB", 1, 800, 900, 1400, 900, 8),
    ]
    g.pours = [
        Pour("vcc_pour", "VCC", 2, [0, 0, 4000, 0, 4000, 2500, 0, 2500]),
        Pour("gnd_pour", "GND", 4, [0, 0, 4000, 0, 4000, 2500, 0, 2500]),
    ]
    g.vias = [Via(f"gnd_via_{i}", "GND", 400 + i * 500, 500, 24, 12) for i in range(6)]
    g.meta = {
        "current_by_net": CURRENT_BY_NET,
        "caps": ([Capacitor("bulk", 10e-6, 0.05, 5e-9)] if faults else
                 [Capacitor("bulk", 10e-6, 0.05, 5e-9),
                  Capacitor("mid", 100e-9, 0.01, 1e-9),
                  Capacitor("hi", 1e-9, 0.005, 0.2e-9)]),
        "faults": ["copper_bottleneck_5mil", "decoupling_missing"] if faults else [],
    }
    return g


def capacitors_from_case(g: SemanticGraph) -> list[Capacitor]:
    return g.meta.get("caps", [])


def main() -> None:
    out = Path(__file__).resolve().parents[3] / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    for name, faults in (("case_b_before.json", True), ("case_b_after.json", False)):
        g = build_case_b(faults=faults)
        p = out / name
        p.write_text(g.to_json(indent=2), encoding="utf-8")
        print(f"[written] {p} hash={g.hash()[:16]} metrics={g.metrics()}")


if __name__ == "__main__":
    main()
