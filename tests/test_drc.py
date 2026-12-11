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


def test_drc_guard_fails_closed_on_unknown_result_format():
    """DRC 后端返回无法识别的格式时，护栏必须失败（fail-closed）而非假通过。

    旧实现 _drc_count 对未知类型 return 0 → 前后都是 0 → at<=bt 成立 →
    护栏放行，形成"看似有护栏、实际没检查"的假安全。
    """
    from lcv.graph.builder import build_from_file
    from lcv.tx import Transaction, FixOp
    g = build_from_file(Path(__file__).resolve().parents[1] / "outputs" / "case_a_before.json")
    # 后端返回无法识别的类型（既无 total 属性也不是 dict）
    bad_backend = lambda graph: "some unrecognized result"
    tx = Transaction(g, drc_check=bad_backend, require_drc=True)
    _, rep = tx.dry_run([FixOp("noop", lambda x: None)])
    drc = next(x for x in rep.guards if x.name == "drc_recheck")
    assert not drc.passed, "未知 DRC 格式不得让护栏通过"
    assert "无法识别" in drc.detail


def test_drc_count_parses_known_formats():
    """_drc_count 正确解析合法格式（对象.total / dict.total / dict.violations）。"""
    from lcv.tx import Transaction
    class R:
        total = 7
    assert Transaction._drc_count(R()) == 7
    assert Transaction._drc_count({"total": 3}) == 3
    assert Transaction._drc_count({"violations": [1, 2, 3]}) == 3
    assert Transaction._drc_count({"violations": None}) == 0
