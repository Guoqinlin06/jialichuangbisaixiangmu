"""真实 DRC 护栏回归：严格模式 + 几何后端检出能力。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import SemanticGraph, Stackup, Layer, Material, Track, Net  # noqa: E402
from lcv.tx import Transaction, FixOp  # noqa: E402
from lcv.drc import GeometryDrcBackend, make_drc_backend  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5))])
    return SemanticGraph("drc", st)


def test_geometry_drc_detects_short():
    g = _g()
    g.nets = [Net("A"), Net("B")]
    g.tracks = [Track("a", "A", 1, 0, 0, 1000, 0, 10),
                Track("b", "B", 1, 0, 5, 1000, 5, 10)]
    r = GeometryDrcBackend(clearance_mil=6)(g)
    assert r.total >= 1
    assert any(v["kind"] == "short_risk" for v in r.violations)


def test_geometry_drc_ignores_far_tracks():
    g = _g()
    g.nets = [Net("A"), Net("B")]
    g.tracks = [Track("a", "A", 1, 0, 0, 1000, 0, 10),
                Track("b", "B", 1, 0, 500, 1000, 500, 10)]
    r = GeometryDrcBackend(clearance_mil=6)(g)
    assert not any(v["kind"] == "short_risk" for v in r.violations)


def test_strict_mode_rejects_missing_drc():
    g = _g()
    op = FixOp("noop", lambda x: None)
    _, rep = Transaction(g).dry_run([op])
    assert not rep.ok
    gdrc = next(x for x in rep.guards if x.name == "drc_recheck")
    assert not gdrc.passed


def test_explicit_skip_documented():
    g = _g()
    _, rep = Transaction(g, require_drc=False).dry_run([FixOp("noop", lambda x: None)])
    gdrc = next(x for x in rep.guards if x.name == "drc_recheck")
    assert gdrc.passed and "跳过" in gdrc.detail


def test_drc_backend_factory():
    b = make_drc_backend("geometry")
    assert isinstance(b, GeometryDrcBackend)
    try:
        make_drc_backend("none")
        assert False, "none should raise"
    except ValueError:
        pass
