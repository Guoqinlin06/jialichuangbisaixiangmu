@echo off
REM 案例 A 一键复现：6层DDR3板端到端闭环（Windows）
setlocal
cd /d "%~dp0.."
set PYTHONPATH=src

echo [1/7] 生成案例A
python src\lcv\cases\case_a.py
echo [2/7] 构图
python -m lcv.cli graph build outputs\case_a_before.json
echo [3/7] 核查(defer to before)
python -m lcv.cli check ddr-skew --graph outputs\case_a_before.json --report outputs\before.json
python -m lcv.cli check impedance --graph outputs\case_a_before.json --report outputs\check_imp_before.json
python -m lcv.cli check return-path --graph outputs\case_a_before.json --report outputs\check_rp_before.json
echo [4.3] 修复 Dry-Run
python -m lcv.cli fix ddr-skew --graph outputs\case_a_before.json --dry-run --report outputs\fix_dry.json
echo [4.2] 修复 Commit
python -m lcv.cli fix ddr-skew --graph outputs\case_a_before.json --commit --output outputs\case_a_fixed.json --report outputs\fix_commit.json
echo [5] 复验
python -m lcv.cli check ddr-skew --graph outputs\case_a_fixed.json --report outputs\after.json
echo [6] 对照
python -m lcv.cli diff outputs\before.json outputs\after.json --output outputs\diff.json
echo DONE
