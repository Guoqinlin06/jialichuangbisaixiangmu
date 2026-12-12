#!/usr/bin/env bash
# lcv 全案例一键复现（CI 与本地通用）
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src

echo "========== 回归测试（统一入口 ci_run_tests.py） =========="
# 此前本脚本内联了两份过期的模块清单（第10轮的 15 / 33 个模块），
# 与 CI 和 README 声称的 275 项不符。统一调用唯一权威入口，避免口径漂移。
python scripts/ci_run_tests.py

echo "========== 案例 A：DDR 闭环 =========="
python src/lcv/cases/case_a.py
python -m lcv.cli graph build outputs/case_a_before.json
python -m lcv.cli check ddr-skew --graph outputs/case_a_before.json --report outputs/before.json
python -m lcv.cli check impedance --graph outputs/case_a_before.json --report outputs/check_imp_before.json
python -m lcv.cli check return-path --graph outputs/case_a_before.json --report outputs/check_rp_before.json
python -m lcv.cli plan 50 --height 0.2 --er 4.5 --report outputs/impedance_plan.json
python -m lcv.cli check emi --graph outputs/case_a_before.json --report outputs/check_emi.json
python -m lcv.cli check erc --graph outputs/case_a_before.json --report outputs/check_erc.json
python -m lcv.cli fix ddr-skew --graph outputs/case_a_before.json --iterative --round 3 --report outputs/iterative_report.json
python -m lcv.cli fix ddr-skew --graph outputs/case_a_before.json --dry-run --report outputs/fix_dry.json
python -m lcv.cli fix ddr-skew --graph outputs/case_a_before.json --commit --output outputs/case_a_fixed.json --report outputs/fix_commit.json
python -m lcv.cli check ddr-skew --graph outputs/case_a_fixed.json --report outputs/after.json
python -m lcv.cli diff outputs/before.json outputs/after.json --output outputs/diff.json

echo "========== 案例 B/D：进阶报告 =========="
python src/lcv/cases/case_b.py
python -m lcv.cli advanced --output outputs/advanced_report.json

echo "========== 案例 C：制造包核验 =========="
SCH="$(cd "$(dirname "$0")/.." && pwd)/fixtures/manufacturing/网表.enet"
if [ -f "$SCH" ]; then
  python -m lcv.cli offline --schematic "$SCH" --report outputs/offline_metrics.json
  python -m lcv.cli verify --schematic "$SCH" --output outputs/verify_report.json
else
  python -m lcv.cli offline
  python -m lcv.cli verify --output outputs/verify_report.json
fi

echo "========== 验收自检（16 项逐项证据核对） =========="
PYTHONPATH=src python scripts/selfcheck_acceptance.py
echo "========== 全部复现完成 =========="
