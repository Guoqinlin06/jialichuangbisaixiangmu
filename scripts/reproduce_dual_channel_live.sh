#!/usr/bin/env bash
# 真实 EDA 工程双通道交叉校验一键复现
# 用法：bash scripts/reproduce_dual_channel_live.sh [sessionId]
# 两条独立 API 路径导出 + 门禁比对，输出 evidence/ 与 outputs/dual_channel_live.json
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src

SESSION="${1:-b7664cee-2947-4dcc-b4a0-b59bfd52254d}"
echo "========== 双通道实测（真实 EDA 会话 $SESSION） =========="

echo "--- 通道 A：EDA 图元 get 接口 ---"
lceda-pro invoke --session "$SESSION" --code-file probe/export_graph.js 2>/dev/null \
  | grep '^{' > evidence/channel_a.json

echo "--- 通道 B：EDA 网络/ID 独立接口 ---"
lceda-pro invoke --session "$SESSION" --code-file probe/channel_b_export.js 2>/dev/null \
  | grep '^{' > evidence/channel_b.json

echo "--- 门禁比对 ---"
python -m lcv.cli dual-check \
  --channel-a evidence/channel_a.json \
  --channel-b evidence/channel_b.json \
  --report outputs/dual_channel_live.json

echo "========== 双通道实测完成 =========="
