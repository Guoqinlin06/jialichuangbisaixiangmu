"""ECO 一键闭环回归：重布→护栏→门禁→写回（dry-run 到门禁）。"""

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Net, Via,
)
from lcv.eco_flow import eco_write_back  # noqa: E402
from lcv.solvers.eco import eco_local_reroute  # noqa: E402


def _g():
    st = Stackup(layers=[Layer(1, "L", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("eco", st)
    g.nets = [Net("NET0"), Net("LOCKED")]
    g.tracks = [
        Track("t0", "NET0", 1, 0, 0, 500, 0, 10),
        Track("locked_t", "LOCKED", 1, 0, 100, 500, 100, 10),
    ]
    g.vias = [Via("locked_v", "LOCKED", 250, 100, 24, 12)]
    return g


def test_eco_reaches_gate_in_dry_run():
    g = _g()
    alt = eco_local_reroute(g, "NET0", new_path=[(0, 0), (500, 0)])["graph"]
    r = eco_write_back(g, "NET0", new_path=[(0, 0), (500, 0)],
                       alt_graph=alt, drc_check=None)
    assert r.stage == "gate"
    assert r.ok
    assert r.gate["allow_write_back"]


def test_no_alt_graph_blocks():
    g = _g()
    r = eco_write_back(g, "NET0", new_path=[(0, 0), (500, 0)],
                       alt_graph=None, drc_check=None)
    assert not r.ok
    assert r.stage == "gate"
    assert "未提供离线通道" in r.reason


def test_locked_objects_intact():
    g = _g()
    r = eco_write_back(g, "NET0", locked_ids={"locked_t", "locked_v"},
                       new_path=[(0, 0), (500, 0)], drc_check=None)
    assert r.eco["locked_objects_intact"]
    guard = next(x for x in r.guards if x["name"] == "locked_hash")
    assert guard["passed"]


def test_eco_changes_only_target_net():
    g = _g()
    before_locked = copy.deepcopy([t for t in g.tracks if t.net == "LOCKED"])
    ec = eco_local_reroute(g, "NET0", new_path=[(0, 0), (500, 0)])
    after_locked = [t for t in ec["graph"].tracks if t.net == "LOCKED"]
    assert len(after_locked) == len(before_locked)
    assert [t.id for t in after_locked] == [t.id for t in before_locked]
