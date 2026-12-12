"""差分对几何核查回归：等长 / 线宽 / 间距 / 换层对称。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Net, Via,
)
from lcv.solvers.diffpair import diff_pair_report  # noqa: E402


def _g(tracks, vias=None):
    st = Stackup(layers=[Layer(1, "TOP", "signal", 0.035, Material("FR4", 4.5)),
                         Layer(2, "BOTTOM", "signal", 0.035, Material("FR4", 4.5))],
                 board_thickness_mm=1.6)
    g = SemanticGraph("dp", st)
    g.nets = [Net("USB_DP"), Net("USB_DN")]
    g.tracks = tracks
    g.vias = vias or []
    return g


def test_matched_pair_passes():
    """平行等长的一对 → PASS，且耦合长度≈共行长度。"""
    tracks = [
        Track("p1", "USB_DP", 1, 0, 0, 1000, 0, 10),
        Track("n1", "USB_DN", 1, 0, 20, 1000, 20, 10),   # 中心距 20 mil → 边到边 10 mil
    ]
    r = diff_pair_report(_g(tracks), "USB_DP", "USB_DN")
    assert r["verdict"] == "PASS", r["failed_items"]
    assert r["skew_mm"] < 0.01
    assert abs(r["min_spacing_mm"] - (20 - 10) * 0.0254) < 0.005
    assert r["coupled_length_mm"] > 25.0     # 1000 mil ≈ 25.4 mm 全程共行


def test_length_mismatch_fails():
    tracks = [
        Track("p1", "USB_DP", 1, 0, 0, 1000, 0, 10),
        Track("n1", "USB_DN", 1, 0, 30, 1200, 30, 10),   # 长 200 mil ≈ 5.08 mm
    ]
    r = diff_pair_report(_g(tracks), "USB_DP", "USB_DN")
    assert r["verdict"] == "FAIL"
    assert "length_match" in r["failed_items"]
    assert r["skew_mm"] > 5.0


def test_spacing_violation_fails():
    tracks = [
        Track("p1", "USB_DP", 1, 0, 0, 1000, 0, 10),
        Track("n1", "USB_DN", 1, 0, 10, 1000, 10, 10),   # 边到边 0 mm
    ]
    r = diff_pair_report(_g(tracks), "USB_DP", "USB_DN")
    assert "spacing" in r["failed_items"]


def test_via_symmetry_and_neckdown():
    """一侧多一个过孔 → 换层不对称；扇出收窄只作信息项，不参与判定。"""
    tracks = [
        Track("p1", "USB_DP", 1, 0, 0, 500, 0, 10),
        Track("p2", "USB_DP", 1, 500, 0, 500, 0, 8),      # 8 mil 扇出段（长度 0，仅验证集合）
        Track("p3", "USB_DP", 2, 500, 0, 1000, 0, 10),
        Track("n1", "USB_DN", 1, 0, 20, 1000, 20, 10),
    ]
    vias = [Via("v1", "USB_DP", 500, 0, 24, 12),
            Via("v2", "USB_DP", 600, 0, 24, 12)]
    r = diff_pair_report(_g(tracks, vias), "USB_DP", "USB_DN")
    assert "layer_symmetry" in r["failed_items"]
    assert r["pos"]["main_width_mil"] == 10.0


def test_missing_net_reports_error():
    r = diff_pair_report(_g([]), "USB_DP", "USB_DN")
    assert r["verdict"] == "FAIL"
    assert "error" in r
