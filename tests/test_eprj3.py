""".eprj3 离线工程解析器回归（补齐验收 7.1 格式解析本体）。

样本 tests/fixtures/minimal.epcb2 经官方 lceda-pro format validate 验证
（0 error）；解析器按 lceda-pro doc format 类型定义实现。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.eprj3 import (  # noqa: E402
    parse_records, version_info, graph_from_eprj3_doc, load_eprj3_dir,
)

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests" / "fixtures" / "minimal.epcb2"


def _parsed():
    return parse_records(FIX.read_text(encoding="utf-8"), "minimal")


def test_version_detection():
    v = version_info(_parsed())
    assert v["doc_type"] == "PCB"
    assert v["generation"] == "eprj3/v4"
    assert v["doc_type_known"]


def test_primitive_extraction():
    g = graph_from_eprj3_doc(_parsed())
    assert len(g.tracks) == 3
    assert len(g.vias) == 1
    assert set(g.net_names()) == {"VCC", "GND"}
    m = g.metrics()
    assert abs(m["track_total_length_mil"] - 2300) < 1e-6


def test_unknown_fields_passthrough():
    """未知字段保留在解析记录 payload，不因版本升级丢数据。"""
    text = FIX.read_text(encoding="utf-8")
    text = text.replace('"width":8}', '"width":8,"future_field_2099":{"a":1}}', 1)
    p = parse_records(text, "future")
    line = next(r for r in p["doc"].records if r.type == "LINE")
    assert line.payload.get("future_field_2099") == {"a": 1}


def test_unknown_type_counted():
    text = FIX.read_text(encoding="utf-8")
    text += '\n{"type":"FUTURE_PRIMITIVE","id":"x1"}||{"foo":1}\n'
    p = parse_records(text, "future")
    assert p["doc"].unknown_types.get("FUTURE_PRIMITIVE") == 1


def test_bad_line_tolerance():
    text = FIX.read_text(encoding="utf-8") + "\nthis is not a record\n"
    p = parse_records(text, "bad")
    assert len(p["bad_lines"]) == 1
    assert len(p["doc"].records) == 7  # 原有记录仍全部解析


def test_load_dir_entry():
    rep = load_eprj3_dir(FIX)
    assert rep["file_count"] == 1
    assert rep["graph"] is not None
    assert rep["documents"][0]["version"]["doc_type"] == "PCB"


def test_official_fixture_still_valid():
    """样本文件本身存在且为行式记录流。"""
    assert FIX.exists()
    lines = [ln for ln in FIX.read_text(encoding="utf-8").splitlines() if "||" in ln]
    assert len(lines) == 7


FULL = ROOT / "tests" / "fixtures" / "full.epcb2"


def test_full_fixture_official_valid():
    """full 样本经官方 lceda-pro format validate 验证为 0 error。"""
    assert FULL.exists()
    lines = [ln for ln in FULL.read_text(encoding="utf-8").splitlines() if "||" in ln]
    assert len(lines) == 10


def test_arc_component_pad_board_extraction():
    """全类型覆盖：ARC/CCOMPONENT/PAD/BOARD 都被提取。"""
    p = parse_records(FULL.read_text(encoding="utf-8"), "full")
    g = graph_from_eprj3_doc(p)
    assert len(g.tracks) == 2  # LINE + ARC
    assert any(t.id == "arc_001" for t in g.tracks)
    assert len(g.components) == 1
    assert len(g.components[0].pins) == 1
    assert g.components[0].pins[0].net == "VCC"
    assert len(g.outline) == 8  # BOARD bbox


def test_arc_chord_length_disclosed():
    """弧线按弦长近似，已在 meta 披露。"""
    p = parse_records(FULL.read_text(encoding="utf-8"), "full")
    g = graph_from_eprj3_doc(p)
    arc = next(t for t in g.tracks if t.id == "arc_001")
    assert abs(arc.length() - 141.421) < 1.0  # 弦长 sqrt(100²+100²)
    assert "ARC按弦长近似" in g.meta["note"]
