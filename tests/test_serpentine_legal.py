"""蛇形绕线几何合法性回归（阶段5第8轮）。

新增：蛇形折点越过 board outline bbox 时放弃修复，记录 skew_fix_skipped，
宁可 skew 超差也不制造越界走线（3.2 修复闭环的几何护栏）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Net, Track,
)
from lcv.solvers.ddr import fix_skew, ByteLane, SkewResult  # noqa: E402


def _case(outline, trace_y=30):
    st = Stackup(layers=[Layer(1, "L", "signal", 1.6)])
    g = SemanticGraph("d", st)
    g.outline = outline
    g.nets = [Net("DQ0"), Net("DQS0")]
    g.tracks = [Track("dq", "DQ0", 1, 100, trace_y, 500, trace_y, 10),
                Track("dqs", "DQS0", 1, 100, 5000, 900, 5000, 10)]
    lane = ByteLane("DQ0", ["DQ0"], "DQS0", None, g.tracks)
    res = SkewResult("DQ0", "DQS0", 600, {"DQ0": 300, "DQS0": 600},
                     {"DQ0": -300}, 300, 50, ["DQ0"], -250)
    return g, lane, res


def test_outside_board_rejected():
    g, lane, res = _case([0, 0, 1000, 0, 1000, 60, 0, 60])  # 窄板框
    g2 = fix_skew(g, lane, res)
    skipped = g2.meta.get("skew_fix_skipped", [])
    assert any(s.get("reason") == "serpentine_outside_board_outline" for s in skipped)
    assert len(g2.tracks) == 2  # 未接受蛇形


def test_inside_board_accepted():
    g, lane, res = _case([0, 0, 1000, 0, 1000, 3000, 0, 3000], trace_y=1500)  # 板框内居中
    g2 = fix_skew(g, lane, res)
    assert g2.meta.get("skew_fix") is not None
    assert len(g2.tracks) > 2  # 蛇形被接受


def test_no_outline_uses_existing_guard():
    """无板框时不新增检查，仍按空间预检工作。"""
    g, lane, res = _case([])
    g2 = fix_skew(g, lane, res)
    assert g2.meta.get("skew_fix") is not None or g2.meta.get("skew_fix_skipped") is not None
