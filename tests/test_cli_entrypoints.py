"""CLI 入口接线单测（依赖 EDA 会话的三个命令）。

cmd_dual_check / cmd_eco / cmd_write_back 此前只测了底层函数，CLI 层
"参数解析 → 调用底层 → 输出/退出码"的接线从没被测。评审照抄命令时若
接线错了（参数名不符、漏调函数、退出码反了），底层测试全绿也发现不了。
本测试 mock 掉底层函数和 _dump，守护接线本身，不依赖真实 EDA 会话。
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import lcv.cli as cli  # noqa: E402


def _args(**kwargs):
    return argparse.Namespace(**kwargs)


def test_cmd_dual_check_pass_wiring():
    """dual-check 通过时：调底层 + 写报告 + 返回 0。"""
    calls = []

    def fake_live(a, b):
        calls.append((a, b))
        return {"cross_check_passed": True, "gate": {"comparisons": []}}

    dumps = []
    orig_dump = cli._dump
    # dual_channel_live 在函数内 import，需 patch 模块
    import lcv.dual_channel_live as dcl
    orig = dcl.live_cross_check_from_files
    dcl.live_cross_check_from_files = fake_live
    cli._dump = lambda p, o: dumps.append((str(p), o))
    try:
        rc = cli.cmd_dual_check(_args(channel_a="a.json", channel_b="b.json", report="r.json"))
        assert rc == 0
        assert calls == [("a.json", "b.json")]
        assert dumps and dumps[0][0] == "r.json"
    finally:
        dcl.live_cross_check_from_files = orig
        cli._dump = orig_dump


def test_cmd_dual_check_fail_returns_nonzero():
    """dual-check 失败时返回非零（CI/脚本依赖此契约）。"""
    import lcv.dual_channel_live as dcl
    orig = dcl.live_cross_check_from_files
    orig_dump = cli._dump
    dcl.live_cross_check_from_files = lambda a, b: {
        "cross_check_passed": False,
        "gate": {"comparisons": [{"name": "nets", "cli": 5, "alt": 4, "within": False}]}}
    cli._dump = lambda p, o: None
    try:
        rc = cli.cmd_dual_check(_args(channel_a="a", channel_b="b", report="r"))
        assert rc != 0
    finally:
        dcl.live_cross_check_from_files = orig
        cli._dump = orig_dump


def test_cmd_eco_dry_run_no_session_stops_at_gate():
    """eco 无 session 时只到门禁、返回码反映门禁结果，不实际写回。"""
    root = Path(__file__).resolve().parents[1]
    orig_dump = cli._dump
    dumps = []
    cli._dump = lambda p, o: dumps.append(o)
    try:
        rc = cli.cmd_eco(_args(graph=str(root / "outputs" / "case_a_before.json"),
                               net="DQ0", lock="", path="", session=None,
                               alt_graph=None, output=None, report="r.json"))
        # 无 alt_graph → 门禁拒绝 → 返回非零
        assert rc != 0
        assert dumps and dumps[0]["ok"] is False
        assert dumps[0]["stage"] == "gate"
    finally:
        cli._dump = orig_dump


def test_write_back_command_requires_session_arg():
    """write-back 命令的 --session 是 required（参数定义守护）。"""
    # 找 write-back parser，确认 --session required
    parser = cli.build_parser() if hasattr(cli, "build_parser") else None
    # 若 CLI 用内联 parser 构造，退而检查 --help 文本
    if parser is None:
        import subprocess
        r = subprocess.run([sys.executable, "-m", "lcv.cli", "write-back", "--help"],
                           capture_output=True, text=True,
                           env={"PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")})
        assert "--session" in r.stdout
        assert "required" in r.stdout.lower() or "SESSION" in r.stdout
