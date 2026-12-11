"""DDR Fly-by 飞行时间核查回归（验收 3.1 字面要求）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Net,
)
from lcv.solvers.ddr import flight_time_report, ddr_report  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("ft", st)
    g.nets = [Net("ADDR0"), Net("DQ0"), Net("DQS0")]
    # 三段 fly-by 链：端点相接
    g.tracks = [
        Track("a1", "ADDR0", 1, 0, 0, 1000, 0, 6),
        Track("a2", "ADDR0", 1, 1000, 0, 2000, 0, 6),
        Track("a3", "ADDR0", 1, 2000, 0, 3000, 0, 6),
        Track("dq", "DQ0", 1, 0, 100, 500, 100, 7),
        Track("dqs", "DQS0", 1, 0, 200, 500, 200, 7),
    ]
    return g


def test_flyby_chain_detected():
    r = flight_time_report(_g())
    addr = next(c for c in r["chains"] if c["net"] == "ADDR0")
    assert addr["topology"] == "fly-by"
    assert addr["segment_count"] == 3
    assert len(addr["per_hop_ps"]) == 3


def test_flight_time_accumulates():
    r = flight_time_report(_g())
    addr = next(c for c in r["chains"] if c["net"] == "ADDR0")
    assert abs(addr["total_flight_ps"] - sum(addr["per_hop_ps"])) < 0.01
    assert addr["arrival_ps"][-1] == addr["total_flight_ps"]


def test_equal_hops_no_violation():
    r = flight_time_report(_g())
    addr = next(c for c in r["chains"] if c["net"] == "ADDR0")
    assert addr["hop_skew_ps"] < 1e-6
    assert not addr["violations"]


def test_unequal_hops_flagged():
    g = _g()
    g.tracks[2] = Track("a3", "ADDR0", 1, 2000, 0, 4000, 0, 6)  # 第三段加倍
    r = flight_time_report(g, tolerance_ps=10.0)
    addr = next(c for c in r["chains"] if c["net"] == "ADDR0")
    assert addr["hop_skew_ps"] > 10.0
    assert addr["violations"]


def test_ddr_report_exposes_flight_time():
    d = ddr_report(_g())
    assert "flight_time" in d
    assert d["summary"]["max_flight_time_ps"] > 0


def test_topology_two_segment_flyby_and_t_and_point():
    """阶段二3.1拓扑判定边界：两段链=fly-by、三路共点=T、单段=点对点。"""
    from lcv.graph.model import Track
    from lcv.solvers.ddr import extract_byte_lanes, infer_topology

    def topology(tracks):
        g = _g()
        g.nets = [Net("DQ0")]
        g.tracks = tracks
        return infer_topology(g, extract_byte_lanes(g)[0])

    # 两段链：一个中间连接点 (100,0) 被两条线共用 → fly-by
    two = [Track("a", "DQ0", 1, 0, 0, 100, 0, 6),
           Track("b", "DQ0", 1, 100, 0, 200, 0, 6)]
    assert topology(two) == "fly-by"
    # 单段：点对点
    assert topology([Track("a", "DQ0", 1, 0, 0, 100, 0, 6)]) == "point-to-point"
    # 三路共用端点：T 型
    tee = [Track("a", "DQ0", 1, 0, 0, 100, 0, 6),
           Track("b", "DQ0", 1, 0, 0, 0, 100, 6),
           Track("c", "DQ0", 1, 0, 0, -100, 0, 6)]
    assert topology(tee) == "T"


def test_fix_skew_zero_length_track_no_crash():
    """零长度走线（退化点）不得让 fix_skew 除零崩溃。"""
    from lcv.graph.model import SemanticGraph, Stackup, Layer, Material, Net, Track
    from lcv.solvers.ddr import fix_skew, SkewResult
    st = Stackup(layers=[Layer(1, "L", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("t", st)
    g.nets = [Net("DQ0")]
    g.tracks = [Track("t1", "DQ0", 1, 100, 100, 100, 100, 6),
                Track("t2", "DQ0", 1, 200, 200, 200, 200, 6)]
    sr = SkewResult("lane", "DQ0", 0.0, {"DQ0": 0.0}, {"DQ0": -10.0},
                    10.0, 5.0, [], -5.0)
    out = fix_skew(g, "DQ0", sr)  # 不应抛 ZeroDivisionError
    assert len(out.tracks) == 2  # 零长度线跳过，未新增绕线
