"""离散电阻网格 IR-Drop 回归（补齐验收 4.2 字面要求）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.solvers.pdn_grid import (  # noqa: E402
    PDNGrid, GridEdge, CurrentSource, solve_ir_drop, ir_drop_report,
    sheet_resistance_ohm, via_resistance_ohm,
)


def _single_resistor():
    g = PDNGrid()
    g.add_node(0, 0)
    g.add_node(1, 0)
    g.edges.append(GridEdge(0, 1, 1.0))
    g.fixed_nodes[0] = 1.2
    g.sources.append(CurrentSource(1, -1.0))
    return g


def test_analytic_single_resistor():
    """解析特例：1Ω 电阻通过 1A → 压降 1V。"""
    r = solve_ir_drop(_single_resistor())
    assert abs(r["max_ir_drop_v"] - 1.0) < 1e-4
    assert abs(r["node_voltages_v"][1] - 0.2) < 1e-4


def test_kcl_conservation():
    r = solve_ir_drop(_single_resistor())
    assert r["kcl_ok"]


def test_grid_report_kcl_and_scale():
    r = ir_drop_report(20, 15, load_current_a=3.0, load_x_mm=18, load_y_mm=13)
    assert r["kcl_ok"]
    assert r["node_count"] == 144
    # 压降随电流线性增长
    r2 = ir_drop_report(20, 15, load_current_a=6.0, load_x_mm=18, load_y_mm=13)
    assert abs(r2["max_ir_drop_v"] - 2 * r["max_ir_drop_v"]) < 1e-5


def test_sheet_and_via_resistance_positive():
    assert sheet_resistance_ohm() > 0
    assert via_resistance_ohm(1.6, 0.3) > 0
    assert via_resistance_ohm(1.6, 0.3) < 1.0  # 数量级合理


def test_report_includes_grid_irdrop():
    rep = Path(__file__).resolve().parents[1] / "outputs" / "advanced_report.json"
    assert rep.exists(), "仓库应提交 advanced_report.json，不允许静默跳过"
    import json
    d = json.loads(rep.read_text(encoding="utf-8"))
    pdn = d.get("cases", {}).get("B", {}).get("pdn_before", {})
    assert "ir_drop" in pdn
    assert pdn["ir_drop"].get("node_count", 0) > 0
