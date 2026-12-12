"""文档数字与真实报告一致性守护（评审会拿文档和JSON对照）。

历史问题：代码迭代后 skew 裕量从早期 47.1ps 变为 40.6ps、语义标注率
从 34% 变为 31.51%，但多个文档未同步，评审交叉核对会发现对不上。
本测试锁定当前权威数字，任何代码改动导致报告变化时强制同步文档。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

DOCS = [ROOT / "README.md"] + sorted((ROOT / "docs").glob("*.md"))


def _load(name):
    p = ROOT / "outputs" / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def test_skew_margin_numbers_match_report():
    d = _load("diff.json")
    if not d:
        return
    after = round(d["summary"]["after"]["worst_margin_ps"], 1)
    # 当前真实报告的唯一权威值：+40.6ps（早期文档曾写 +47.1）
    assert abs(after - 40.6) < 0.1
    stale = "+47.1" in "\n".join(p.read_text(encoding="utf-8") for p in DOCS)
    assert not stale, "文档仍含过期 skew 裕量 +47.1（应为 +40.6）"


def test_semantic_annotation_rate_matches_report():
    v = _load("verify_report.json")
    if not v:
        return
    st = v.get("semantic_rebuild", {}).get("stats", {})
    rate = st.get("annotation_rate_pct")
    assert rate is not None and abs(rate - 31.51) < 0.1
    stale = "标注率 34%" in "\n".join(p.read_text(encoding="utf-8") for p in DOCS)
    assert not stale, "文档仍含过期标注率 34%（应为 31.51%）"


def test_pdn_and_thermal_numbers_match():
    a = _load("advanced_report.json")
    if not a:
        return
    b = a["cases"]["B"]
    assert abs(b["pdn_before"]["max_impedance_ohm"] - 87.96) < 0.1
    assert abs(b["pdn_after"]["max_impedance_ohm"] - 27.11) < 0.1
    assert abs(b["thermal_before"]["temperature_rise_c"] - 4.56) < 0.1
    assert abs(b["thermal_after_optimize"]["temperature_rise_c"] - 3.74) < 0.1


def test_interception_rate_match():
    v = _load("verify_report.json")
    if not v:
        return
    i = v["interception"]
    assert i["rate_pct"] == 100.0 and i["false_positive_count"] == 0


def test_guard_count_wording_consistent():
    """README 已澄清：3 项 guard 列表 + 2 项事务机制 = 五道安全保障。"""
    d = _load("fix_commit.json")
    if not d:
        return
    guards = d.get("guards", [])
    assert len(guards) == 3
    assert {g["name"] for g in guards} == {"locked_hash", "netlist_equiv", "drc_recheck"}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "五道安全保障" in readme and "3 项" in readme


def test_demo_html_matches_current_reports():
    """demo.html 必须与当前报告重新生成的结果一致（静态快照防过期）。"""
    import subprocess
    demo = ROOT / "docs" / "demo.html"
    if not demo.exists():
        return
    before = demo.read_bytes()
    env = __import__("os").environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src")
    try:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_demo_video.py")],
                       cwd=ROOT, env=env, capture_output=True)
        after = demo.read_bytes()
        assert before == after, "demo.html 与当前报告不同步，请重新运行 generate_demo_video.py"
    finally:
        # 测试无副作用：无论断言成败都恢复文件原字节
        demo.write_bytes(before)


def test_acceptance_report_numbers_match_sources():
    """docs/验收报告.md 的关键数字须与 outputs 报告一致（总报告非过期快照）。"""
    d = _load("diff.json")
    v = _load("verify_report.json")
    rp = ROOT / "docs" / "验收报告.md"
    if not rp.exists():
        return
    txt = rp.read_text(encoding="utf-8")
    after = d["summary"]["after"]["worst_margin_ps"]
    assert f"{after:.3f}" in txt
    assert f"{v['interception']['rate_pct']}%" in txt
    assert "非人工填写" in txt


def test_acceptance_report_uses_unique_test_count():
    """总报告须显示唯一测试数（模块只跑一次），不得用重复引用累加虚增。"""
    rp = ROOT / "docs" / "验收报告.md"
    if not rp.exists():
        return
    txt = rp.read_text(encoding="utf-8")
    assert "自检唯一测试" in txt
    assert "模块只跑一次" in txt
    # 唯一数应远小于逐项引用累计（约 143 vs 239），且不含旧的虚高表述
    assert "自检执行测试 238" not in txt


def test_readme_acceptance_wording_honest():
    """README 的 8.2 声明必须与真实交付一致：视频已交付则不得再写'暂缓'。"""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "16 项验收全部完成" in readme
    assert "8.2 部分完成" not in readme
    assert "演示视频暂缓" not in readme
    # 声称已交付就必须真有文件，且 README 确实引用了它
    assert (ROOT / "docs" / "demo.mp4").exists() and (ROOT / "docs" / "demo.mp4").stat().st_size > 100_000
    assert "docs/demo.mp4" in readme
