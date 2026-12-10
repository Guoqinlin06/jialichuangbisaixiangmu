"""真实 EDA 双通道交叉校验回归（两条独立 API 路径实测）。"""

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.dual_channel_live import (  # noqa: E402
    live_cross_check, channel_b_to_graph,
)

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / "evidence" / "channel_a.json"
B = ROOT / "evidence" / "channel_b.json"


def _envs():
    return json.loads(A.read_text(encoding="utf-8")), json.loads(B.read_text(encoding="utf-8"))


def test_real_eda_cross_check_passes():
    a, b = _envs()
    r = live_cross_check(a, b)
    assert r["cross_check_passed"]
    assert len(r["gate"]["comparisons"]) == 5
    assert all(c["within"] for c in r["gate"]["comparisons"])


def test_channel_b_graph_aligns():
    _, b = _envs()
    g = channel_b_to_graph(b["value"])
    assert g.metrics()["via_count"] == 1
    assert abs(g.metrics()["track_total_length_mil"] - 1200) < 1e-6
    assert g.meta["aggregate_only"]


def test_mismatch_is_rejected():
    a, b = _envs()
    bad = copy.deepcopy(b)
    bad["value"]["metrics"]["via_count"] = 99  # 模拟通道B读到不同过孔数
    r = live_cross_check(a, bad)
    assert not r["cross_check_passed"]
    via = next(c for c in r["gate"]["comparisons"] if c["name"] == "via_count")
    assert not via["within"]


def test_disclosure_present():
    a, b = _envs()
    r = live_cross_check(a, b)
    assert "metric_alignment" in r["disclosure"]
    assert "line_count" in r["disclosure"]["metric_alignment"]
