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


def test_reports_are_sorted_json():
    """所有提交报告由 _dump(sort_keys=True) 生成：重新序列化后键序不变。"""
    for name in ("diff.json", "verify_report.json", "advanced_report.json",
                 "offline_metrics.json"):
        p = ROOT / "outputs" / name
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        canon = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
        # _dump 用 sort_keys；规范化换行后文本应完全一致
        norm = lambda s: s.replace("\r\n", "\n").strip()
        assert norm(canon) == norm(p.read_text(encoding="utf-8")), name
