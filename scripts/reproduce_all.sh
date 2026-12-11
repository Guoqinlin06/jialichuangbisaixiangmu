#!/usr/bin/env bash
# lcv 全案例一键复现（CI 与本地通用）
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src

echo "========== 回归测试 =========="
python -c "
import sys
sys.path.insert(0,'tests')
import test_core as c, test_advanced as a, test_manufacturing as m
import test_drc as d, test_upgrade as u, test_offline as o
import test_emi as em, test_erc as er, test_iterative as it
import test_flight as fl, test_si_impairments as si, test_eco_flow as ef
import test_stencil as st, test_impedance_plan as ip
import test_dual_channel_live as dl
t=p=f=0
for mod in (c,a,m,d,u,o,em,er,it,fl,si,ef,st,ip,dl):
    for n in sorted(x for x in dir(mod) if x.startswith('test_')):
        t+=1
        try: getattr(mod,n)(); p+=1
        except Exception as e: print('FAIL',mod.__name__,n,repr(e)); f+=1
print('TOTAL',t,'passed',p,'failed',f)
sys.exit(1 if f else 0)
"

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

echo "========== 阶段5第10轮：全量测试 + 报告契约 =========="
PYTHONPATH=src python - <<'PY'
import sys
sys.path.insert(0, "tests")
mods = [__import__(n) for n in (
    "test_core", "test_advanced", "test_manufacturing", "test_drc", "test_upgrade", "test_writeback", "test_cli_entrypoints",
    "test_offline", "test_emi", "test_erc", "test_iterative", "test_flight",
    "test_si_impairments", "test_eco_flow", "test_stencil", "test_impedance_plan",
    "test_dual_channel_live", "test_determinism", "test_cli_errors", "test_roundtrip",
    "test_units", "test_gate_boundary", "test_thermal_idempotent",
    "test_serpentine_legal", "test_report_schema", "test_pdn_grid", "test_eprj3",
    "test_mcp_protocol", "test_impedance_targets", "test_kelvin", "test_report_determinism", "test_doc_numbers", "test_physics_reference",
)]
t = p = f = 0
for mod in mods:
    for name in sorted(x for x in dir(mod) if x.startswith("test_")):
        t += 1
        try:
            getattr(mod, name)(); p += 1
        except Exception as e:
            print(f"FAIL {mod.__name__}.{name}: {str(e)[:120]}"); f += 1
print(f"[TESTS] total={t} passed={p} failed={f}")
if f:
    raise SystemExit(1)
PY

echo "========== 全部复现完成 =========="
