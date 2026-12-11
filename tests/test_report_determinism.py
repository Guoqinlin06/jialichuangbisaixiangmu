"""报告字节级确定性回归（验收门⑤：同一输入重复运行结果一致）。

历史 bug：
- cli._dump 未 sort_keys → diff.json 的 dict key 顺序跨进程漂移；
- real_faults.detect_real_faults 用 set 迭代 → detected 列表顺序漂移。
两者数值都不变，但报告字节不同，会导致"重复运行 hash 一致"检查失败。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def test_dump_uses_sorted_keys():
    """_dump 输出必须 sort_keys（key 顺序固定）。"""
    src = (ROOT / "src" / "lcv" / "cli.py").read_text(encoding="utf-8")
    assert "sort_keys=True" in src


def test_detect_real_faults_order_stable():
    """detect_real_faults 对同一输入的结果顺序稳定（跨调用）。"""
    from lcv.manufacturing.real_faults import detect_real_faults, parse_bom
    fp = ROOT / "fixtures" / "manufacturing"
    bom = parse_bom((fp / "BOM.csv").read_text(encoding="utf-8-sig"))
    sch = {"networks": {"N1": ["U1.1", "U1.2"], "N2": ["U1.3"]}}
    probe = {"components": {"U1": {"angle": 0}}}
    # 构造污染：把 N2 成员并入 N1
    dirty = {
        "bom": json.loads(json.dumps(bom)),
        "fp": {"components": {"U1": {"angle": 90}}},
        "sch": {"networks": {"N1": ["U1.1", "U1.2", "U1.3"], "N2": []}},
    }
    ref = {"bom": json.loads(json.dumps(bom)),
           "fp": {"components": {"U1": {"angle": 0}}}, "sch": sch}
    a = detect_real_faults(dirty, ref)
    b = detect_real_faults(dirty, ref)
    assert a == b
    # 顺序按 kind 稳定
    kinds = [x["kind"] for x in a]
    assert kinds == sorted(kinds)


def test_histogram_keys_numeric_order_stable():
    """制造核验的 size_histogram key 为 int，序列化后呈数值序（1,2,...12）。

    这是有意的稳定顺序（Counter int key + json.dumps sort_keys 按 int 排），
    锁定它防止有人改成依赖 set 迭代导致报告字节漂移。
    """
    p = ROOT / "outputs" / "verify_report.json"
    assert p.exists(), "仓库应提交 verify_report.json，不允许静默跳过"
    d = json.loads(p.read_text(encoding="utf-8"))
    hist = d["schematic_baseline"]["comparison"]["topology"]["rebuilt_size_histogram"]
    keys = [int(k) for k in hist]
    assert keys == sorted(keys), f"histogram key 顺序不稳定: {keys}"


def test_reports_parseable():
    """所有提交的 JSON 报告可被标准解析（防止截断/损坏）。"""
    for name in ("diff.json", "verify_report.json", "advanced_report.json",
                 "offline_metrics.json"):
        p = ROOT / "outputs" / name
        if p.exists():
            assert isinstance(json.loads(p.read_text(encoding="utf-8")), dict), name


def test_check_ddr_report_not_overwritten_by_empty_probe():
    """check_ddr-skew.json 须是正常案例A报告，不得被空图边界探测覆盖。

    曾两次踩坑：用空图跑默认 report 路径把证据报告写成 lanes=0 空报告。
    """
    p = ROOT / "outputs" / "check_ddr-skew.json"
    assert p.exists(), "仓库应提交 check_ddr-skew.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    assert len(d.get("lanes", [])) >= 1, "报告被空图覆盖了（lanes=0）"
    assert d["summary"]["total_violations"] >= 1, "案例A应检出skew违规"


def test_offline_report_paths_are_portable():
    """offline_metrics.json 来源路径须相对，不含本机绝对路径。"""
    import json
    p = ROOT / "outputs" / "offline_metrics.json"
    ch = json.loads(p.read_text(encoding="utf-8"))["channel"]
    for k in ("gerber_zip", "schematic", "flying_probe"):
        v = ch.get(k)
        if not v:
            continue
        assert not v.startswith(("D:", "C:", "/")), f"{k} 仍是绝对路径: {v}"
        assert "WORKBUDDY" not in v, f"{k} 泄露本地目录: {v}"


def test_portable_path_stable_regardless_cwd():
    """_portable_path 用模块加载时固定的项目根，不随运行时 cwd 漂移。

    上次失败根因：相对PYTHONPATH下 __file__ 是相对路径，若运行时 resolve()
    且调用方 chdir 过，会算出错误根。此测试锁定修复。
    """
    import os
    from lcv.offline import _portable_path
    p = ROOT / "fixtures" / "manufacturing" / "Gerber.zip"
    expected = "fixtures/manufacturing/Gerber.zip"
    assert _portable_path(p) == expected
    cwd = Path.cwd()
    try:
        os.chdir(ROOT / "src")
        assert _portable_path(p) == expected, "cwd 改变不应影响路径规范化"
    finally:
        os.chdir(cwd)


def test_verify_report_paths_are_portable():
    """verify_report.json 的 source/source_files 须相对，跨 clone 字节一致。"""
    import json
    p = ROOT / "outputs" / "verify_report.json"
    text = p.read_text(encoding="utf-8")
    assert "WORKBUDDY" not in text, "verify 报告泄露本地目录"
    assert "D://" not in text and "D:/AI" not in text, "verify 报告含绝对路径"
    d = json.loads(text)
    assert d["flying_probe_check"]["source"].startswith("fixtures/")
