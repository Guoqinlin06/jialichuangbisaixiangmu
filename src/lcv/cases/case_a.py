"""案例 A：6 层 DDR3 高速板，可复现地注入三类故障。

故障注入（对齐阶段执行计划）：
  ① DQ0 字节组内某数据线被拉长 → skew 超限
  ② 叠层参数填错（介质 er 从 4.5 改为 3.6，线宽 7mil）→ 阻抗偏差超 ±5%
  ③ 制造一条跨分割回流路径 → return-path 检出断裂

对照基准：
  - 阻抗：板厂叠层表 50Ω（reference_impedance_ohms）
  - 时序：EDA 长度统计 → ps（本工具按 er_eff 换算）
  - 回流：注入缺口位置 [xlo,ylo,xhi,yhi]

输出一个可直接被 `lcv graph build` 消费的 canonical JSON。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# 允许 `python src/lcv/cases/case_a.py` 直接运行
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lcv.graph.model import (  # noqa: E402
    Component, Layer, Material, Net, Pin, Pour, SemanticGraph, Stackup, Track, Via,
)


def build_case_a(*, faults: bool = True, variant: str = "before") -> SemanticGraph:
    """构造案例 A。faults=True 注入故障；variant = before|after。"""
    fr4 = Material("FR4", 4.5, 0.02)
    wrong = Material("FR4-wrong", 3.6, 0.02) if faults else fr4
    st = Stackup(
        layers=[
            Layer(1, "L1", "signal", 1.4, fr4, 1.0),
            Layer(2, "GND1", "plane", 1.4, fr4, 1.0),
            Layer(3, "L3", "signal", 1.4, fr4, 1.0),
            Layer(4, "L4", "signal", 1.4, fr4, 1.0),
            Layer(5, "GND2", "plane", 1.4, fr4, 1.0),
            Layer(6, "L6", "signal", 1.4, wrong if faults else fr4, 1.0),
        ],
        board_thickness_mm=1.6,
        reference_impedance_ohms=50.0,
    )
    g = SemanticGraph(f"caseA-DDR3-{variant}", st, source="synth")

    # 网络：DDR3 字节组 + 地址/控制 + 电源
    dq_nets = [f"DQ{i}" for i in range(8)]
    g.nets = [Net(n) for n in dq_nets + ["DQS0", "DM0", "ADDR0", "ADDR1", "CLK", "GND", "VDD"]]

    # 器件：控制器 + 4 颗 DDR3
    u1 = Component("U1", "BGA-96", "DDR3 Controller", 1000, 1000, layer=1)
    g.components.append(u1)
    for i, ref in enumerate(["U2", "U3", "U4", "U5"]):
        c = Component(ref, "FBGA-78", "DDR3 1Gb", 2500 + i * 600, 1000, layer=1)
        c.pins = [Pin("DQ0", dq_nets[i], c.x, c.y), Pin("GND", "GND", c.x, c.y + 100)]
        g.components.append(c)

    # DQ0 字节组走线：DQS 参考 1500mil，各 DQ 线尽量等长
    ref_len = 1500.0
    g.tracks.append(Track("t_dqs", "DQS0", 1, 500, 500, 500 + ref_len, 500, 7))
    base_len = 1480.0  # 微小于参考，skew 在阈值内
    # DQ 线间距 60mil（物理合理：7mil 线宽 + 蛇形绕线空间），真实 DDR 布线间距远大于线宽
    for i, net in enumerate(dq_nets):
        length = base_len + (i % 3) * 5
        g.tracks.append(Track(f"t_{net}", net, 1, 500, 600 + i * 60,
                              500 + length, 600 + i * 60, 7))
    g.tracks.append(Track("t_dm", "DM0", 1, 500, 1100, 500 + base_len, 1100, 7))
    # 地址线 fly-by：三段链状
    g.tracks += [
        Track("t_addr0_1", "ADDR0", 1, 400, 300, 1200, 300, 6),
        Track("t_addr0_2", "ADDR0", 1, 1200, 300, 2000, 300, 6),
        Track("t_addr0_3", "ADDR0", 1, 2000, 300, 2800, 300, 6),
    ]
    # 故障①：把 DQ0 拉长到 skew 超限（参考 1500mil，DQ0 改成 600mil → skew 巨大）
    if faults and variant == "before":
        g.tracks = [Track("t_DQ0", "DQ0", 1, 500, 600, 1100, 600, 7) if t.id == "t_DQ0" else t
                    for t in g.tracks]

    # 电源/地平面对：整板覆铜（layer 2 / 5）
    g.pours = [
        Pour("gnd_plane_1", "GND", 2, [0, 0, 5000, 0, 5000, 2500, 0, 2500], priority=0),
        Pour("gnd_plane_2", "GND", 5, [0, 0, 5000, 0, 5000, 2500, 0, 2500], priority=0),
    ]
    # 回流过孔：分布在 DQ 线附近
    g.vias = [Via(f"gnd_via_{i}", "GND", 600 + i * 400, 500, 24, 12) for i in range(10)]

    # 故障③：在 GND1 平面制造缺口 x=1600..2000，ADDR0 主干线跨越它
    g.meta["reference"] = {
        "impedance_ohms": 50.0,
        "skew_threshold_ps": 50.0,
        "split_gap": [1600.0, 200.0, 2000.0, 400.0],
    }
    if faults and variant == "before":
        from lcv.solvers.returnpath import inject_split_fault
        g = inject_split_fault(g, "ADDR0", "t_addr0_2", (1600, 200), (2000, 400))
        g.meta["reference"] = {
            "impedance_ohms": 50.0,
            "skew_threshold_ps": 50.0,
            "split_gap": [1600.0, 200.0, 2000.0, 400.0],
            "injected_faults": ["skew_DQ0", "stackup_er_wrong", "split_return_ADDR0"],
        }
    g.meta["variant"] = variant
    g.meta["faults"] = faults
    return g


def main() -> None:
    out = Path(__file__).resolve().parents[3] / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    before = build_case_a(faults=True, variant="before")
    after = build_case_a(faults=False, variant="after")
    for name, g in (("case_a_before.json", before), ("case_a_after.json", after)):
        p = out / name
        p.write_text(g.to_json(indent=2), encoding="utf-8")
        print(f"[written] {p}  hash={g.hash()[:16]}  metrics={g.metrics()}")


if __name__ == "__main__":
    main()
