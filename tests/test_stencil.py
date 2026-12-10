"""钢网 Paste Mask 解析回归（验收 7.1 字面缺口）。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.manufacturing.gerber import GerberLayer, Flash, Draw  # noqa: E402
from lcv.manufacturing.stencil import (  # noqa: E402
    parse_stencil_openings, stencil_vs_pads, stencil_report,
)


def _layers():
    cu = GerberLayer("GTL", [Flash(100, 100, "10", 40), Flash(300, 100, "10", 40)],
                     [], [], "mil")
    st = GerberLayer("GTP", [Flash(100, 100, "10", 40), Flash(300, 100, "10", 20)],
                     [Draw(0, 0, 50, 0, "10", 6)], [], "mil")
    return st, cu


def test_parse_openings_only_flashes():
    st, _ = _layers()
    r = parse_stencil_openings(st)
    assert r["opening_count"] == 2  # draw 不计为开口
    assert r["contour_segments"] == 1


def test_area_ratio_detects_insufficient_paste():
    st, cu = _layers()
    op = parse_stencil_openings(st)
    r = stencil_vs_pads(op, cu)
    assert r["matched_count"] == 2
    assert r["unmatched_count"] == 0
    # 第二个开口直径 20 vs 焊盘 40 → 面积比 0.25 < 0.66
    assert r["risky_count"] == 1
    assert any(x["risk"] == "insufficient_paste" for x in r["risky_openings"])


def test_stencil_report_side_matching():
    st, cu = _layers()
    r = stencil_report([st], [cu])
    assert r["total_openings"] == 2
    assert r["layers"][0]["side"] == "top"
    assert "caveat" in r
