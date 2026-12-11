"""验收报告 Schema 契约回归（阶段5第9轮）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.report_schema import validate, SCHEMAS  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "outputs"


def _load(name):
    p = OUT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def test_known_schemas():
    assert set(SCHEMAS) >= {"ddr", "emi", "erc", "verify", "dual_check", "plan", "advanced"}


def test_real_reports_conform():
    mapping = {
        "ddr": "after.json",
        "emi": "check_emi.json",
        "erc": "check_erc.json",
        "verify": "verify_report.json",
        "dual_check": "dual_channel_live.json",
        "plan": "impedance_plan.json",
        "advanced": "advanced_report.json",
    }
    for schema, fname in mapping.items():
        rep = _load(fname)
        assert rep is not None, f"验收报告 {fname} 未入库（评审需看到证据）"
        ok, errors = validate(schema, rep)
        assert ok, f"{fname} ({schema}): {errors[:3]}"


def test_validate_rejects_missing_field():
    ok, errors = validate("ddr", {})
    assert not ok
    assert any("missing field" in e for e in errors)


def test_validate_rejects_bad_type():
    ok, errors = validate("emi", {"radiator_count": "many", "radiators": [], "assumptions": {}})
    assert not ok
    assert any("radiator_count" in e for e in errors)


def test_pct_range_check():
    ok, errors = validate("plan", {"target_ohm": 50, "candidates": [],
                                   "recommended": None, "deviation_pct": 150})
    assert not ok
    assert any("percent range" in e for e in errors)
