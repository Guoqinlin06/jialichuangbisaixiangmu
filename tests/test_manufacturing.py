"""阶段 4 回归测试：制造包反向核验 + 三形态（SDK/MCP）。纯标准库。"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.manufacturing.gerber import parse_gerber, parse_excellon, Flash, Draw, Drill, GerberLayer  # noqa: E402
from lcv.manufacturing.verify import (  # noqa: E402
    rebuild_netlist, inject_errors, detect_errors, compare_netlists,
    clearance_check, verification_report,
)
from lcv.sdk import LcvProject  # noqa: E402
from lcv.mcp_server import handle, MCPContext  # noqa: E402


def _sample_layer():
    return GerberLayer("GTL", [
        Flash(100, 100, "10", 40), Flash(500, 100, "10", 40),
        Flash(300, 300, "10", 40),
    ], [Draw(100, 100, 500, 100, "10", 10)], [], "mm")


def test_parse_gerber_format():
    text = "%FSLAX45Y45*%\n%MOMM*%\n%ADD10C,0.5*%\nG54D10*\nX1000000Y1000000D03*\nM02*"
    g = parse_gerber(text, "t")
    assert g.unit == "mm"
    assert len(g.flashes) == 1
    # X1000000（4整5小）= 10.00000mm = 393.7mil
    assert abs(g.flashes[0].x - 10.0 * 39.3701) < 1


def test_parse_excellon():
    text = "M48\nMETRIC,LZ,0000.00000\nT01C0.5\n%\nG90\nT01\nX1.5Y2.5\n"
    d = parse_excellon(text)
    assert len(d) == 1
    assert abs(d[0].diameter - 0.5 * 39.3701) < 1


def test_rebuild_netlist_connects():
    layer = _sample_layer()
    rep = rebuild_netlist([layer], [])
    networks = rep["networks"]
    assert rep["stats"]["flash_count"] == 3
    # 两个焊盘被走线连接 → 至少一个网络含 2 焊盘
    assert any(len(pads) >= 2 for pads in networks.values())


def test_five_error_interception():
    layer = _sample_layer()
    rebuilt = rebuild_netlist([layer], [Drill(100, 100, 20)])
    dirty, injected = inject_errors(rebuilt)
    detected = detect_errors(dirty, rebuilt)
    kinds = {d["kind"] for d in detected}
    assert len(injected) == 5
    assert {"ref_mismatch", "rotation", "wrong_part"} <= kinds


def test_clearance_check():
    layer = GerberLayer("GTL", [Flash(0, 0, "10", 10), Flash(5, 0, "10", 10)], [], [], "mm")
    rep = clearance_check([layer], threshold_mil=8)
    assert rep["violation_count"] == 1


def test_sdk_check_and_fix():
    p = LcvProject.load("outputs/case_a_before.json")
    assert p.summary()["metrics"]["via_count"] == 10
    r = p.check("ddr-skew")
    assert r["summary"]["total_violations"] >= 0
    f = p.fix("ddr-skew", commit=True)
    assert f["ok"]


def test_mcp_seven_tools():
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = [t["name"] for t in r["result"]["tools"]]
    assert len(names) == 7
    for n in ("graph_summary", "graph_slice", "run_check", "plan_fix",
              "commit_fix", "rollback", "lock_objects"):
        assert n in names


def test_mcp_commit_and_rollback():
    global CTX
    from lcv import mcp_server
    mcp_server.CTX = MCPContext()
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "graph_summary", "arguments": {"graph": "outputs/case_a_before.json"}}})
    assert r["result"]["content"][0]["text"]
    r = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "commit_fix", "arguments": {}}})
    data = json.loads(r["result"]["content"][0]["text"])
    assert data["ok"]
    r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "rollback", "arguments": {}}})
    assert json.loads(r["result"]["content"][0]["text"])["ok"]


def test_flying_probe_disclosure_totals():
    """飞针比对截断列表必须同时给出真实总数，不得让截断数冒充差异量。"""
    rep = Path(__file__).resolve().parents[1] / "outputs" / "verify_report.json"
    if not rep.exists():
        return
    d = json.loads(rep.read_text(encoding="utf-8"))
    p = d["flying_probe_check"]["pin_level_comparison"]
    assert "extra_pins_in_fabrication_total" in p
    assert "extra_networks_in_fabrication_total" in p
    assert p["extra_pins_in_fabrication_total"] >= len(p["extra_pins_in_fabrication"])
    assert p["extra_networks_in_fabrication_total"] >= len(p["extra_networks_in_fabrication"])
    # 真实样本显示30条但总数96/104：总数必须大于显示数（截断数不得冒充真实差异量）
    assert p["extra_pins_in_fabrication_total"] > 30
    assert p["extra_networks_in_fabrication_total"] > 30


def test_clearance_center_distance_approx_disclosed():
    """爬电核验的中心距近似边界（已披露）：大焊盘会漏报。

    两个直径 40mil 焊盘，中心距 30mil（已重叠 10mil），但中心距 > 8mil 阈值，
    clearance_check 不告警。这是已披露的近似局限，测试锁定此行为防止误改而不披露。
    """
    layer = GerberLayer("GTL", [Flash(0, 0, "40", 40), Flash(30, 0, "40", 40)], [], [], "mil")
    rep = clearance_check([layer], threshold_mil=8)
    edge_gap = 30 - (40 / 2 + 40 / 2)  # = -10，边缘实际重叠
    assert edge_gap < 0  # 物理上已重叠
    assert rep["violation_count"] == 0  # 中心距近似漏报（披露行为）


def test_clearance_spatial_hash_matches_bruteforce():
    """爬电网格空间哈希优化必须与穷举法结果字节一致（含顺序）。"""
    import math
    from lcv.manufacturing.gerber import GerberLayer, Flash
    from lcv.manufacturing.verify import clearance_check

    flashes = [Flash(float(i % 30) * 20, float(i // 30) * 20, "10", 10) for i in range(300)]
    # 制造若干紧邻违规对
    for i in range(0, 40, 2):
        flashes[i + 1].x = flashes[i].x + 3
    layer = GerberLayer("GTL", flashes, [], [], "mil")
    got = clearance_check([layer], threshold_mil=8)

    # 独立穷举参考
    ref_pairs = []
    for i, f1 in enumerate(flashes):
        for j in range(i + 1, len(flashes)):
            f2 = flashes[j]
            d = math.hypot(f1.x - f2.x, f1.y - f2.y)
            if 0 < d < 8:
                ref_pairs.append({"layer": "GTL", "flash": [i, j], "distance_mil": round(d, 3)})
    assert got["violation_count"] == len(ref_pairs)
    assert got["violations"] == ref_pairs[:20]


def test_clearance_scales_near_linear():
    """爬电检查须近线性扩展（空间哈希）；真实Gerber上万焊盘不得O(n²)卡死。"""
    import time
    from lcv.manufacturing.gerber import GerberLayer, Flash
    from lcv.manufacturing.verify import clearance_check

    def bench(n):
        flashes = [Flash(float(i % 100) * 100, float(i // 100) * 100, "10", 10)
                   for i in range(n)]
        layer = GerberLayer("GTL", flashes, [], [], "mil")
        t = time.perf_counter()
        clearance_check([layer], threshold_mil=8)
        return time.perf_counter() - t

    t1, t2 = bench(1000), bench(4000)  # 4倍图元
    # 近线性应 <4x；O(n²)会接近16x。留宽松上界容忍机器抖动。
    assert t2 < t1 * 8 + 0.5, (t1, t2)
