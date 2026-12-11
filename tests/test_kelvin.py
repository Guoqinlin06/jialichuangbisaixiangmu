"""开尔文采样几何判定回归（阶段三验收 5.2）。

立项要求"FB 采样线开尔文接法 + 几何判定 + 故障注入 + 风险项与修复建议"。
案例 B 的 fb_sense 距芯片近、距负载远端远，是非开尔文接法，应被检出。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.cases.case_b import build_case_b  # noqa: E402
from lcv.solvers.kelvin import (  # noqa: E402
    kelvin_sense_check, inject_non_kelvin_fault, inject_kelvin_fix,
)


def test_kelvin_detects_non_kelvin_in_case_b():
    """案例 B 的 fb_sense 是非开尔文接法，须检出并给出修复建议。"""
    rep = kelvin_sense_check(build_case_b())
    assert rep["sense_nets"] == ["FB"]
    assert rep["power_nets"] == ["VCC"]
    assert rep["checked"] == 1
    assert not rep["passed"]
    assert len(rep["risks"]) == 1
    risk = rep["risks"][0]
    assert risk["kind"] == "non_kelvin_sense"
    assert risk["track_id"] == "fb_sense"
    assert "距芯片" in risk["detail"] and "负载远端" in risk["detail"]
    assert "输出电容" in risk["suggestion"] or "负载端" in risk["suggestion"]


def test_kelvin_fault_injection_and_fix():
    """故障注入保持检出；修复注入（采样移到负载端）后风险清零。"""
    g = build_case_b()
    assert not kelvin_sense_check(inject_non_kelvin_fault(g))["passed"]
    fixed = kelvin_sense_check(inject_kelvin_fix(g))
    assert fixed["passed"]
    assert fixed["risks"] == []


def test_kelvin_no_false_positive_when_sense_near_load():
    """采样线本就在负载端时不得误报（避免只会喊'有风险'的假检测）。"""
    g = build_case_b()
    fixed = inject_kelvin_fix(g)
    rep = kelvin_sense_check(fixed)
    assert rep["passed"], "正确开尔文接法不应被判为风险"


def test_kelvin_report_integrated_in_advanced():
    """阶段三报告须含开尔文判定对照（故障检出 + 修复生效）。"""
    import json
    p = Path(__file__).resolve().parents[1] / "outputs" / "advanced_report.json"
    if not p.exists():
        return
    b = json.loads(p.read_text(encoding="utf-8"))["cases"]["B"]
    assert "kelvin_sense_before" in b
    assert "kelvin_sense_after_fix" in b
    assert not b["kelvin_sense_before"]["passed"]  # 故障态检出
    assert b["kelvin_sense_after_fix"]["passed"]   # 修复后通过
