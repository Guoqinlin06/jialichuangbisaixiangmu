"""双通道门禁容差边界回归（阶段5第6轮）。

发现并修复真 bug：count_tolerance=0（默认）时原判断 abs_tol>0 为假，
计数类指标误走相对偏差分支，导致 via 50→51（rel=2%）被误放行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import SemanticGraph, Stackup, Layer, Via, Track  # noqa: E402
from lcv.dual_channel import compare_graphs  # noqa: E402


def _g(nvia=0, track_len=1000):
    st = Stackup(layers=[Layer(1, "L", "signal", 1.6)])
    g = SemanticGraph("g", st)
    g.vias = [Via(f"v{i}", "N", i, i, 24, 12) for i in range(nvia)]
    if track_len:
        g.tracks = [Track("t", "N", 1, 0, 0, track_len, 0, 6)]
    return g


def test_count_zero_tolerance_strict():
    """默认 count_tolerance=0 必须严格：50→51 个过孔拒绝。"""
    r = compare_graphs(_g(50), _g(51))
    via = next(c for c in r.comparisons if c.name == "via_count")
    assert not via.within
    assert not r.allow_write_back


def test_explicit_count_tolerance_allows():
    r = compare_graphs(_g(50), _g(51), count_tolerance=1)
    assert r.allow_write_back


def test_identical_graphs_allowed():
    assert compare_graphs(_g(50), _g(50)).allow_write_back


def test_geometry_relative_tolerance():
    """几何类用相对偏差：1000→1010mil (1%) 默认2%容差内放行。"""
    r = compare_graphs(_g(0, 1000), _g(0, 1010))
    track = next(c for c in r.comparisons if c.name == "track_total_length_mil")
    assert track.within
    assert r.allow_write_back


def test_geometry_over_tolerance_rejected():
    r = compare_graphs(_g(0, 1000), _g(0, 1100))  # 10%
    track = next(c for c in r.comparisons if c.name == "track_total_length_mil")
    assert not track.within


def test_gate_rejects_nan_inf_and_zero_baseline():
    """双通道门禁健壮性：NaN/inf/零基线不得 fail-open 放行（核心写回安全机制）。"""
    from lcv.graph.model import SemanticGraph, Stackup, Layer, Material
    from lcv.dual_channel import compare_graphs
    st = Stackup(layers=[Layer(1, "L", "signal", 1.4, Material("FR4", 4.5))])
    A, B = SemanticGraph("A", st), SemanticGraph("B", st)
    base = dict(component_count=10, net_count=10,
                track_total_length_mil=1000.0, pour_total_area_mil2=1000.0, via_count=10)

    def gate(ma, mb):
        A.metrics = lambda m=ma: m
        B.metrics = lambda m=mb: m
        return compare_graphs(A, B)

    assert not gate({**base, "track_total_length_mil": float("nan")}, base).allow_write_back
    assert not gate({**base, "track_total_length_mil": float("inf")}, base).allow_write_back
    # 零基线不除零：0 vs 有值必须拒绝
    assert not gate({**base, "track_total_length_mil": 0}, base).allow_write_back
