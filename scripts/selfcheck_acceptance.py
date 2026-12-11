"""16 项验收逐项自检（阶段5收尾）。

评审拿 docs/目标验收表.md 逐项核对时的现成答案：
对每项验收运行对应测试模块 + 检查证据报告存在且可解析，输出 PASS/FAIL 表。

用法：PYTHONPATH=src python scripts/selfcheck_acceptance.py
零第三方依赖；退出码 0 = 16 项全通过。
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

# 验收项 → (描述, 测试模块列表, 必需证据报告列表)
ACCEPTANCE: dict[str, tuple[str, list[str], list[str]]] = {
    "1.1": ("语义图构建（器件/网络/铜皮/过孔/走线/层叠）",
            ["test_core", "test_roundtrip"], ["case_a_before.json"]),
    "1.2": ("事务快照+原子回滚（五道护栏）",
            ["test_core", "test_determinism", "test_eco_flow"], ["case_a_fixed.json"]),
    "2.1": ("叠层与阻抗规划求解",
            ["test_impedance_plan", "test_impedance_targets"], ["impedance_plan.json"]),
    "2.2": ("跨分割回流排查", ["test_core"], ["case_a_before.json"]),
    "3.1": ("高速通道/DDR拓扑+飞行时间",
            ["test_core", "test_flight"], ["after.json"]),
    "3.2": ("Skew修复闭环（原地复算）",
            ["test_core", "test_report_determinism"], ["diff.json"]),
    "4.1": ("SI通道分析（S参数/眼图）",
            ["test_si_impairments", "test_si_impairments"], ["advanced_report.json"]),
    "4.2": ("PDN分析（IR-Drop/目标阻抗/谐振峰）",
            ["test_pdn_grid", "test_upgrade"], ["advanced_report.json"]),
    "5.1": ("电-热-EMI快速求解", ["test_emi", "test_advanced"], ["advanced_report.json"]),
    "5.2": ("版图优化（扩铜/缝合过孔/去耦重排）",
            ["test_thermal_idempotent", "test_advanced"], ["advanced_report.json"]),
    "6.1": ("高密度BGA自动扇出", ["test_upgrade"], ["advanced_report.json"]),
    "6.2": ("约束驱动ECO局部重布线",
            ["test_eco_flow", "test_eco_flow"], ["advanced_report.json"]),
    "7.1": ("制造包反向提取（Gerber/钻孔/钢网/坐标/BOM）+ .eprj3解析",
            ["test_manufacturing", "test_stencil", "test_units", "test_eprj3"],
            ["verify_report.json"]),
    "7.2": ("生产包全等价核验（旋转角/爬电/网表等价）",
            ["test_manufacturing", "test_drc"], ["verify_report.json"]),
    "8.1": ("CLI/SDK/MCP三形态跑通案例A",
            ["test_determinism", "test_mcp_protocol", "test_cli_errors"],
            ["case_a_before.json", "dual_channel_live.json"]),
    "8.2": ("开源仓库+中文README+演示材料+CI",
            ["test_report_schema", "test_doc_numbers", "test_report_determinism"],
            ["README.md", "目标验收表.md"]),
}


# 模块只跑一次：多项验收共享同一测试模块时复用结果，避免重复计数/重复执行
_CACHE: dict[str, tuple[int, int, list[str]]] = {}


def _run_module(name: str) -> tuple[int, int, list[str]]:
    if name in _CACHE:
        return _CACHE[name]
    p = f = 0
    fails = []
    try:
        mod = importlib.import_module(name)
    except Exception as e:  # noqa: BLE001
        f += 1
        fails.append(f"import {name}: {e!r}")
    else:
        for fn in sorted(x for x in dir(mod) if x.startswith("test_")):
            try:
                getattr(mod, fn)()
                p += 1
            except Exception as e:  # noqa: BLE001
                f += 1
                fails.append(f"{name}.{fn}: {str(e)[:80]}")
    _CACHE[name] = (p, f, fails)
    return _CACHE[name]


def _run_tests(names: list[str]) -> tuple[int, int, list[str]]:
    p = f = 0
    fails: list[str] = []
    for name in dict.fromkeys(names):  # 单项内去重
        mp, mf, mfail = _run_module(name)
        p += mp
        f += mf
        fails.extend(mfail)
    return p, f, fails


def _check_evidence(files: list[str]) -> list[str]:
    missing = []
    for name in files:
        if name.endswith(".md"):
            p = ROOT / name if (ROOT / name).exists() else ROOT / "docs" / name
        else:
            p = ROOT / "outputs" / name
        if not p.exists():
            missing.append(str(p.relative_to(ROOT)))
            continue
        if p.suffix == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                missing.append(f"{p.name}: 损坏({e})")
    return missing


def main() -> int:
    _CACHE.clear()  # 进程内可重复调用，每次从零计数
    print("=" * 72)
    print("lcv · 16 项验收逐项自检（声称 vs 证据）")
    print("=" * 72)
    all_ok = True
    total_p = total_f = 0
    for code in sorted(ACCEPTANCE):
        desc, mods, evidence = ACCEPTANCE[code]
        p, f, fails = _run_tests(mods)
        miss = _check_evidence(evidence)
        total_p += p
        total_f += f
        ok = (f == 0 and not miss)
        all_ok = all_ok and ok
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {code} {desc[:40]:<40} tests={p} fail={f} evidence={len(evidence)}")
        for x in fails[:3]:
            print(f"        FAIL {x}")
        for x in miss[:3]:
            print(f"        MISSING {x}")
    print("-" * 72)
    # 唯一测试数：每个模块的测试只计一次（多项验收共享模块不重复计数）
    unique_p = sum(v[0] for v in _CACHE.values())
    unique_f = sum(v[1] for v in _CACHE.values())
    print(f"结果: {'16 项全通过' if all_ok else '存在未通过项'} | "
          f"唯一测试 {unique_p} 通过 / {unique_f} 失败 "
          f"（覆盖 {len(_CACHE)} 个模块；逐项引用累计 {total_p} 次）")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
