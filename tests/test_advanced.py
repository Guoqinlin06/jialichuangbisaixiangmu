"""阶段 3 进阶项回归测试：SI / PDN / 电热 / BGA / ECO。纯标准库可跑。"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    Component, Layer, Material, Net, Pour, SemanticGraph, Stackup, Track, Via,
)
from lcv.solvers.si import si_report, sweep_s21, build_segments_from_graph  # noqa: E402
from lcv.solvers.pdn import (  # noqa: E402
    Capacitor, pdn_report, find_resonance, ir_drop, sweep_impedance,
)
from lcv.solvers.thermal import thermal_report, thermal_fixes, ipc2152_bottleneck  # noqa: E402
from lcv.solvers.eco import fanout_bga, eco_local_reroute  # noqa: E402


def _power_graph():
    st = Stackup(layers=[
        Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5)),
        Layer(2, "PWR", "plane", 1.4, Material("FR4", 4.5)),
    ])
    g = SemanticGraph("caseB", st)
    g.nets = [Net("VCC"), Net("GND"), Net("FB")]
    g.tracks = [
        Track("narrow", "VCC", 1, 0, 0, 2000, 0, 5),
        Track("wide", "VCC", 1, 0, 100, 2000, 100, 40),
        Track("fb", "FB", 1, 0, 200, 1500, 200, 8),
    ]
    g.pours = [Pour("vcc", "VCC", 2, [0, 0, 3000, 0, 3000, 2000, 0, 2000])]
    return g


def test_si_report_produces_eye():
    g = _power_graph()
    rep = si_report(g, "FB")
    assert rep["segment_count"] == 1
    assert rep["eye"]["eye_height"] > 0
    assert rep["insertion_loss_db"]["at_5ghz"] < 0


def test_pdn_decoupling_reduces_impedance():
    few = pdn_report([Capacitor("bulk", 10e-6)])
    many = pdn_report([Capacitor("bulk", 10e-6), Capacitor("mid", 100e-9),
                       Capacitor("hi", 1e-9)])
    assert many["max_impedance_ohm"] < few["max_impedance_ohm"]


def test_find_resonance_detects_peak():
    freqs = [1, 10, 100, 1000, 2000]
    zs = [0.1, 0.05, 5.0, 0.08, 0.06]  # 100MHz 处明显峰
    peaks = find_resonance(freqs, zs, top_n=1)
    assert peaks and peaks[0]["freq_mhz"] == 100


def test_ipc2152_bottleneck():
    assert ipc2152_bottleneck(5, 3.0)["is_bottleneck"]
    assert not ipc2152_bottleneck(40, 0.5)["is_bottleneck"]


def test_thermal_expand_copper_reduces_rise():
    g = _power_graph()
    before = thermal_report(g, current_by_net={"VCC": 3.0})
    fix = thermal_fixes(g, "VCC")
    after = thermal_report(fix["graph"], current_by_net={"VCC": 3.0})
    assert after["temperature_rise_c"] <= before["temperature_rise_c"]
    assert fix["stitching_vias_added"] > 0


def test_bga_fanout_drc():
    g = _power_graph()
    g.components = [Component("U1", "BGA", "FPGA", 1000, 1000)]
    r = fanout_bga(g, "U1", pitch_mm=0.5, mode="dogbone")
    assert len(r.tracks) == 9 and len(r.vias) == 9
    assert r.drc_pass


def test_bga_fanout_pitch_range_04_to_08():
    """验收 6.1 字面：0.4–0.8mm pitch 扇出验证（此前只测了 0.5 单点）。

    覆盖两端边界 0.4/0.8 与中间值，确保整个声称区间都通过几何 DRC。
    """
    for pitch in (0.4, 0.5, 0.6, 0.7, 0.8):
        g = _power_graph()
        g.components = [Component("U1", "BGA", "FPGA", 1000, 1000)]
        r = fanout_bga(g, "U1", pitch_mm=pitch, mode="dogbone")
        assert len(r.tracks) == 9 and len(r.vias) == 9, pitch
        assert r.drc_pass, f"pitch={pitch} DRC 失败"
        assert r.pitch_mm == pitch


def test_eco_local_reroute_locked_intact():
    g = _power_graph()
    g.tracks.append(Track("locked_t", "VCC", 1, 500, 500, 900, 500, 10))
    res = eco_local_reroute(g, "FB", locked_ids={"locked_t"},
                            new_path=[(0, 200), (800, 200)])
    assert res["locked_objects_intact"]
    assert res["netlist_signature_before"] == res["netlist_signature_after"]
    assert "fb" in res["removed_ids"]


def test_ir_drop_linear():
    assert abs(ir_drop(2.0, 0.1) - 0.2) < 1e-9


def test_resonance_peak_matches_rlc_analytical():
    """验收 4.2：谐振峰定位须与 RLC 解析解吻合（非仅测手工数组）。

    双电容(100nF/1nF, ESL=1nH) + 平面电感2nH 的反谐振峰，
    解析近似 f=1/(2π√(L·C_small))≈112.5MHz。find_resonance 从真实扫频
    曲线找到的峰应落在该频率附近（对数扫频分辨率约 2%）。
    """
    caps = [Capacitor("big", 100e-9, 0.01, 1e-9),
            Capacitor("small", 1e-9, 0.01, 1e-9)]
    plane_l = 2e-9
    freqs, zs = sweep_impedance(caps, plane_esl=plane_l, plane_esr=0.001,
                                fmin_mhz=10, fmax_mhz=1000, points=500)
    peaks = find_resonance(freqs, zs, top_n=3)
    assert peaks, "应检出反谐振峰"
    f_expect = 1 / (2 * math.pi * math.sqrt(plane_l * 1e-9)) / 1e6
    assert any(abs(p["freq_mhz"] - f_expect) / f_expect < 0.05 for p in peaks), \
        (f_expect, peaks)


def test_dedupe_recommendation_three_tier():
    """验收 5.2：去耦重排建议须按 bulk/中频/高频三段覆盖，且不重复已有容值。"""
    from lcv.solvers.pdn import dedupe_recommendation
    # 空配置：三段都缺，应给 3 条补容建议 + 1 条数量建议
    recs0 = dedupe_recommendation([], 0.1)
    assert len(recs0) == 4
    assert any("10uF" in r for r in recs0)
    assert any("100nF" in r for r in recs0)
    assert any("1nF" in r for r in recs0)
    # 三段齐全且 >=3 颗：不再给补容建议
    full = [Capacitor("bulk", 10e-6), Capacitor("mid", 100e-9),
            Capacitor("hi", 1e-9)]
    assert dedupe_recommendation(full, 0.1) == []
