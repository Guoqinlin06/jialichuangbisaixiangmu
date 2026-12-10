"""版图优化幂等性回归（阶段5第7轮）。

发现并修复：thermal_fixes 重复调用会重复扩铜10%并追加重复id的缝合过孔。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import SemanticGraph, Stackup, Layer, Pour  # noqa: E402
from lcv.solvers.thermal import thermal_fixes  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L", "signal", 1.6), Layer(2, "G", "plane", 1.6)])
    g = SemanticGraph("th", st)
    g.pours = [Pour("p1", "VCC", 2, [0, 0, 1000, 0, 1000, 1000, 0, 1000])]
    return g


def test_second_call_adds_no_vias():
    r1 = thermal_fixes(_g())
    r2 = thermal_fixes(r1["graph"])
    assert r1["stitching_vias_added"] == 6
    assert r2["stitching_vias_added"] == 0


def test_second_call_no_more_copper():
    r1 = thermal_fixes(_g())
    r2 = thermal_fixes(r1["graph"])
    assert abs(r2["after_pour_area_mil2"] - r1["after_pour_area_mil2"]) < 0.01


def test_second_call_hash_unchanged():
    r1 = thermal_fixes(_g())
    r2 = thermal_fixes(r1["graph"])
    assert r1["graph"].hash() == r2["graph"].hash()


def test_no_duplicate_via_ids():
    r1 = thermal_fixes(_g())
    r2 = thermal_fixes(r1["graph"])
    ids = [v.id for v in r2["graph"].vias]
    assert len(ids) == len(set(ids))
