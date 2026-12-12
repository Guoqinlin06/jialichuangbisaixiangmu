"""CI 回归入口：纯标准库跑全部测试模块 + 失败非零退出。

从 .github/workflows/ci.yml 抽出，避免内嵌多行 Python 破坏 YAML 语法。
用法：PYTHONPATH=src python scripts/ci_run_tests.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

MODULES = [
    "test_core", "test_advanced", "test_manufacturing", "test_drc",
    "test_upgrade", "test_writeback", "test_cli_entrypoints", "test_offline", "test_emi", "test_erc", "test_iterative",
    "test_flight", "test_si_impairments", "test_eco_flow", "test_stencil",
    "test_impedance_plan", "test_dual_channel_live", "test_determinism",
    "test_cli_errors", "test_roundtrip", "test_units", "test_gate_boundary",
    "test_thermal_idempotent", "test_serpentine_legal", "test_report_schema",
    "test_pdn_grid", "test_eprj3", "test_mcp_protocol", "test_impedance_targets", "test_kelvin", "test_report_determinism", "test_doc_numbers", "test_physics_reference", "test_llm", "test_sdk_ai", "test_agent", "test_cli_paths", "test_diffpair",
]


def main() -> int:
    mods = [__import__(name) for name in MODULES]
    total = passed = failed = 0
    failures: list[str] = []
    for mod in mods:
        for name in sorted(x for x in dir(mod) if x.startswith("test_")):
            total += 1
            try:
                getattr(mod, name)()
                passed += 1
            except Exception as e:  # noqa: BLE001
                failed += 1
                failures.append(f"{mod.__name__}.{name}: {e!r}")
    for f in failures:
        print("FAIL", f)
    print(f"TOTAL {total} passed {passed} failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
