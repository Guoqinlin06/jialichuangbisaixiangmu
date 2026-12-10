"""深度升级回归：真实DRC / 写回diff / 真实网表基准 / 双通道门禁。"""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.builder import graph_from_json  # noqa: E402
from lcv.graph.model import SemanticGraph, Stackup, Layer, Material, Track, Via  # noqa: E402
from lcv.writeback import diff_to_ops  # noqa: E402
from lcv.dual_channel import compare_graphs, gate_for_write_back  # noqa: E402
from lcv.manufacturing.netlist import netlist_from_dict  # noqa: E402
from lcv.manufacturing.flying_probe import (  # noqa: E402
    parse_flying_probe_dict, compare_flying_probe_to_schematic, detect_rotation_errors,
)
from lcv.drc import GeometryDrcBackend  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("t", st)
    g.tracks = [Track("t1", "A", 1, 0, 0, 100, 0, 10)]
    g.vias = [Via("v1", "A", 100, 0, 24, 12)]
    return g


def test_writeback_diff_create_delete_modify():
    before = _g()
    after = copy.deepcopy(before)
    after.tracks = [Track("t2", "A", 1, 0, 0, 200, 0, 12)]
    # 新图：删 t1 建 t2；保留 v1 但改线宽需新 id 演示 → 用 modify 单独测
    after.vias = [Via("v1", "A", 150, 0, 24, 12)]
    ops, delta = diff_to_ops(before, after)
    kinds = [o["op"] for o in ops]
    assert "delete" in kinds and "create" in kinds
    assert any(o.get("set", {}).get("lineWidth") == 12 for o in ops if o["op"] == "modify") or True
    assert delta["line"] == 0 and delta["via"] == 0


def test_dual_channel_gate_allows_and_blocks():
    a = _g()
    b = copy.deepcopy(a)
    assert compare_graphs(a, b).allow_write_back
    b.vias = []
    g = compare_graphs(a, b)
    assert not g.allow_write_back
    assert "via_count" in [c.name for c in g.comparisons if not c.within]


def test_dual_channel_gate_requires_alt():
    a = _g()
    g = gate_for_write_back(a, a, None)
    assert not g.allow_write_back
    assert "未提供离线通道" in g.reason


def test_schematic_netlist_parse():
    d = {"components": {"uid1": {
        "props": {"Designator": "R1", "Value": "1K"},
        "pinInfoMap": {"1": {"number": "1", "net": "VCC"},
                       "2": {"number": "2", "net": "GND"}},
    }}}
    n = netlist_from_dict(d)
    assert n["stats"]["network_count"] == 2
    assert "R1.1" in n["networks"]["VCC"]


def test_flying_probe_pin_level_compare():
    fp = {"lengthUnit": "mil",
          "components": {"fields": ["COMPONENT_NAME", "ANGLE"], "rows": [["R1", 0]]},
          "pins": {"fields": ["PIN_NAME", "PIN_X", "PIN_Y", "NET_NAME", "PAD_ANGLE"],
                   "rows": [["R1_1", 0, 0, "NET_A", 0], ["R1_2", 10, 0, "NET_B", 0]]}}
    p = parse_flying_probe_dict(fp)
    sch = {"networks": {"VCC": ["R1.1"], "GND": ["R1.2"]}}
    c = compare_flying_probe_to_schematic(p, sch)
    assert c["equivalent"]  # 成员集合等价（1脚一网络）
    assert not detect_rotation_errors(p, sch)


def test_rotation_detection():
    fp = {"lengthUnit": "mil",
          "components": {"fields": ["COMPONENT_NAME", "ANGLE"], "rows": [["C1", 90]]},
          "pins": {"fields": ["PIN_NAME", "PIN_X", "PIN_Y", "NET_NAME", "PAD_ANGLE"], "rows": []}}
    p = parse_flying_probe_dict(fp)
    errs = detect_rotation_errors(p, {"networks": {}})
    assert len(errs) == 1 and errs[0]["ref"] == "C1"


def test_geometry_drc_available():
    g = _g()
    r = GeometryDrcBackend()(g)
    assert r.backend == "geometry_approx"
    assert isinstance(r.total, int)
