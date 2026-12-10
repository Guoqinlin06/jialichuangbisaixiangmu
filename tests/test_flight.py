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
