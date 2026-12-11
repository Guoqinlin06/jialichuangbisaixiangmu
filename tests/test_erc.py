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


def test_erc_guard_fails_closed_on_unknown_result():
    """ERC 后端返回无法识别格式时护栏必须失败，不得因 getattr 默认 0 而假通过。"""
    from lcv.graph.builder import build_from_file
    from lcv.tx import Transaction, FixOp
    root = Path(__file__).resolve().parents[1]
    g = build_from_file(root / "outputs" / "case_a_before.json")
    _, rep = Transaction(g, require_drc=False, erc_check=lambda: "unrecognized").dry_run(
        [FixOp("noop", lambda x: None)])
    guard = next(x for x in rep.guards if x.name == "erc_recheck")
    assert not guard.passed
    assert "无法识别" in guard.detail


def test_erc_guard_accepts_dict_result():
    """ERC 后端返回 dict 格式（by_severity/total）时也须正确解析。"""
    from lcv.graph.builder import build_from_file
    from lcv.tx import Transaction, FixOp
    root = Path(__file__).resolve().parents[1]
    g = build_from_file(root / "outputs" / "case_a_before.json")
    clean = {"backend": "dict-test", "total": 2, "by_severity": {"warning": 2}}
    _, rep = Transaction(g, require_drc=False, erc_check=lambda: clean).dry_run(
        [FixOp("noop", lambda x: None)])
    guard = next(x for x in rep.guards if x.name == "erc_recheck")
    assert guard.passed


def test_hierarchical_ref_not_false_missing_net():
    """层次位号(含点号, 如 U1.A)不得被误报 missing_net_ref。

    net_members 成员形如 "ref.pin"，旧实现 split(".")[0] 把 U1.A.1 截成 U1，
    而 seen 里是 U1.A → 合法设计被误判为 error（ERC护栏假阳性拦截写回）。
    """
    from lcv.erc import check_erc_dict
    data = {"components": {
        "uid1": {"props": {"Designator": "U1.A"},
                 "pinInfoMap": {"1": {"number": "1", "net": "NET0"}}},
        "uid2": {"props": {"Designator": "U1.B"},
                 "pinInfoMap": {"1": {"number": "1", "net": "NET1"}}},
    }}
    r = check_erc_dict(data)
    assert not any(v["kind"] == "missing_net_ref" for v in r.violations), r.violations


def test_ic_ref_with_passive_initial_not_downgraded():
    """以 R/C/L 开头的 IC 位号(RF1/RTC1/LED1)不得误判为无源而降级 warning。

    旧实现 startswith 单字符前缀 → 这些 IC 的未连接引脚降为 warning，
    ERC 护栏只拦 error → 漏报放行（fail-open）。
    """
    from lcv.erc import check_erc_dict

    def severity(ref):
        data = {"components": {"x": {"props": {"Designator": ref},
                "pinInfoMap": {"1": {"number": "1", "net": None}}}}}
        r = check_erc_dict(data)
        uc = [v for v in r.violations if v["kind"] == "unconnected_pin"]
        return uc[0]["severity"] if uc else "none"

    for ic in ("RF1", "RTC1", "LED1", "FPGA1", "U1"):
        assert severity(ic) == "error", (ic, severity(ic))
    # 真无源仍是 warning（不误伤）
    for passive in ("R1", "C5", "L2", "FB1", "TP3", "J1"):
        assert severity(passive) == "warning", (passive, severity(passive))
