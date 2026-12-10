"""语义图全字段序列化往返回归（阶段5第4轮）。

发现并修复真 bug：Net 的 is_differential/diff_pair/members 三字段
在 graph_from_json 中被丢弃，导致差分对与网表成员无法持久化。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Via, Pour, Net, Component, Pin,
)
from lcv.graph.builder import graph_from_json  # noqa: E402


def _rich_graph():
    st = Stackup(
        layers=[Layer(1, "L1", "signal", 1.6, Material("FR4", 4.5, 0.02)),
                Layer(2, "GND", "plane", 1.2, None)],
        board_thickness_mm=1.6, reference_impedance_ohms=50.0,
    )
    g = SemanticGraph("rt", st)
    g.components = [Component("U1", "QFN", "IC", 1.5, 2.5, 90, 1, [
        Pin("1", "NET", 1.1, 2.2, 8, 4), Pin("2", "GND", 1.3, 2.4, 8, 4)])]
    g.nets = [Net("NET", net_class="HS", is_differential=True,
                  diff_pair="NET_N", members=["U1.1"])]
    g.tracks = [Track("t1", "NET", 1, 0, 0, 100, 100, 6.5, locked=True)]
    g.vias = [Via("v1", "GND", 50, 50, 24, 12, start_layer=1, end_layer=2, locked=True)]
    g.pours = [Pour("p1", "GND", 2, [0, 0, 100, 0, 100, 100, 0, 100],
                    priority=2, fill_method="solid", locked=True)]
    return g


def test_net_diff_fields_survive_roundtrip():
    g2 = graph_from_json(json.loads(_rich_graph().to_json()))
    n = g2.nets[0]
    assert n.net_class == "HS"
    assert n.is_differential is True
    assert n.diff_pair == "NET_N"
    assert n.members == ["U1.1"]


def test_all_fields_hash_identical():
    g = _rich_graph()
    g2 = graph_from_json(json.loads(g.to_json()))
    assert g.hash() == g2.hash()


def test_stackup_material_survives():
    g2 = graph_from_json(json.loads(_rich_graph().to_json()))
    assert g2.stackup.board_thickness_mm == 1.6
    assert g2.stackup.reference_impedance_ohms == 50.0
    assert g2.stackup.layers[0].material.name == "FR4"
    assert abs(g2.stackup.layers[0].material.loss_tangent - 0.02) < 1e-9
    assert g2.stackup.layers[1].material is None


def test_geometry_and_locks_survive():
    g2 = graph_from_json(json.loads(_rich_graph().to_json()))
    assert g2.tracks[0].locked is True and abs(g2.tracks[0].width - 6.5) < 1e-9
    assert g2.vias[0].locked and (g2.vias[0].start_layer, g2.vias[0].end_layer) == (1, 2)
    assert g2.pours[0].locked and g2.pours[0].fill_method == "solid"
    assert g2.components[0].pins[0].pad_diameter == 8
