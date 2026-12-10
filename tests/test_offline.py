"""离线通道 + 语义重建 + 真实错误注入回归。纯标准库。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.manufacturing.gerber import GerberLayer, Flash, Draw, Drill  # noqa: E402
from lcv.manufacturing.semantic_rebuild import build_pin_net_map, semantic_rebuild  # noqa: E402
from lcv.manufacturing.real_faults import (  # noqa: E402
    parse_bom, inject_real_faults, detect_real_faults, real_fault_report,
)


def _fp():
    return {
        "source": "test",
        "components": {"C1": {"angle": 0}, "R1": {"angle": 0}},
        "pins": [
            {"name": "C1_1", "x": 100, "y": 100, "net": "NET_1", "angle": 0},
            {"name": "C1_2", "x": 200, "y": 100, "net": "NET_2", "angle": 0},
            {"name": "R1_1", "x": 300, "y": 100, "net": "NET_3", "angle": 0},
        ],
    }


def _sch():
    return {
        "source": "test",
        "networks": {"VCC": ["C1.1", "R1.1"], "GND": ["C1.2", "R1.2"]},
        "components": {},
    }


def _bom_text():
    return ("Designator\tValue\tManufacturer Part\n"
            "C1\t100nF\tCC0603\n"
            "R1\t1K\tR0603\n"
            "J1\tConn\tCONN\n")


def test_pin_net_map():
    m = build_pin_net_map(_fp(), _sch())
    assert m["C1.1"] == "VCC"
    assert m["C1.2"] == "GND"
    assert "C1_1" not in m  # 未连接的飞针引脚不进映射


def test_semantic_rebuild_recovers_real_nets():
    layer = GerberLayer("GTL", [
        Flash(100, 100, "10", 20), Flash(200, 100, "10", 20), Flash(300, 100, "10", 20),
    ], [Draw(100, 100, 300, 100, "10", 10)], [], "mil")
    r = semantic_rebuild([layer], [], _fp(), _sch())
    assert r["stats"]["annotated_flashes"] == 3
    assert set(r["networks"]) == {"VCC", "GND"}
    assert r["stats"]["real_networks_recovered"] == 2


def test_parse_bom():
    b = parse_bom(_bom_text())
    assert b["delimiter"] == "\t"
    assert set(b["refs"]) == {"C1", "R1", "J1"}
    assert b["refs"]["C1"]["value"] == "100nF"


def test_real_faults_all_five_detected():
    bom = parse_bom(_bom_text())
    fp, sch = _fp(), _sch()
    reference = {"bom": dict(bom), "fp": fp, "sch": sch}
    dirty, injected = inject_real_faults(bom, fp, sch)
    detected = detect_real_faults(dirty, reference)
    kinds = {d["kind"] for d in detected}
    assert len(injected) == 5
    assert {"short", "open", "ref_mismatch", "rotation", "wrong_part"} <= kinds


def test_real_fault_report():
    fp, sch = _fp(), _sch()
    sch["source"] = "test"
    r = real_fault_report(_bom_text(), "bom.csv", fp, sch)
    assert r["interception"]["rate_pct"] == 100.0
    assert r["interception"]["false_positive_count"] == 0
