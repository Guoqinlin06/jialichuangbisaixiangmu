"""ERC 复验护栏回归：重复位号/悬空网络/未连接引脚/电源短路。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.erc import check_erc_dict, ERCResult, erc_from_semantic_graph  # noqa: E402
from lcv.graph.model import SemanticGraph, Stackup, Layer, Net  # noqa: E402
from lcv.tx import Transaction, FixOp  # noqa: E402


def _clean():
    return {
        "components": {
            "u1": {"props": {"Designator": "U1"},
                   "pinInfoMap": {
                       "1": {"number": "1", "net": "VCC"},
                       "2": {"number": "2", "net": "GND"}}},
            "r1": {"props": {"Designator": "R1"},
                   "pinInfoMap": {
                       "1": {"number": "1", "net": "VCC"},
                       "2": {"number": "2", "net": "SIG"}}},
            "r2": {"props": {"Designator": "R2"},
                   "pinInfoMap": {
                       "1": {"number": "1", "net": "SIG"},
                       "2": {"number": "2", "net": "GND"}}},
        }
    }


def test_clean_erc():
    r = check_erc_dict(_clean())
    assert r.total == 0 and r.ok


def test_duplicate_ref_detected():
    d = _clean()
    d["components"]["u2"] = {"props": {"Designator": "U1"}, "pinInfoMap": {}}
    r = check_erc_dict(d)
    assert any(v["kind"] == "duplicate_ref" for v in r.violations)


def test_unconnected_pin_severity():
    d = _clean()
    d["components"]["u1"]["pinInfoMap"]["3"] = {"number": "3", "net": ""}
    err = check_erc_dict(d, strict_passives=True)
    warn = check_erc_dict(d, strict_passives=False)
    v_err = next(v for v in err.violations if v["kind"] == "unconnected_pin")
    v_warn = next(v for v in warn.violations if v["kind"] == "unconnected_pin")
    assert v_err["severity"] == "error" and v_warn["severity"] == "error"  # U1 是 IC


def test_floating_net():
    d = _clean()
    d["components"]["r1"]["pinInfoMap"]["2"]["net"] = "LONELY"
    r = check_erc_dict(d)
    assert any(v["kind"] == "floating_net" and v["net"] == "LONELY" for v in r.violations)


def test_erc_guard_blocks_on_error():
    def bad_erc():
        return ERCResult(backend="test", total=1, by_severity={"error": 1},
                         violations=[{"kind": "x"}])
    g = SemanticGraph("t", Stackup(layers=[Layer(1, "L", "signal", 1.4)]))
    g.nets = [Net("N")]
    _, rep = Transaction(g, require_drc=False, erc_check=bad_erc).dry_run(
        [FixOp("noop", lambda x: None)])
    assert not rep.ok
    guard = next(x for x in rep.guards if x.name == "erc_recheck")
    assert not guard.passed


def test_erc_guard_passes_on_clean():
    def clean_erc():
        return ERCResult(backend="test", total=2, by_severity={"warning": 2},
                         violations=[])
    g = SemanticGraph("t", Stackup(layers=[Layer(1, "L", "signal", 1.4)]))
    _, rep = Transaction(g, require_drc=False, erc_check=clean_erc).dry_run(
        [FixOp("noop", lambda x: None)])
    guard = next((x for x in rep.guards if x.name == "erc_recheck"), None)
    assert guard is not None and guard.passed


def test_simplified_erc_from_graph():
    g = SemanticGraph("t", Stackup(layers=[Layer(1, "L", "signal", 1.4)]))
    g.nets = [Net("A"), Net("B")]
    r = erc_from_semantic_graph(g)
    assert r.backend == "semantic-graph-simplified"
    assert r.total == 2
