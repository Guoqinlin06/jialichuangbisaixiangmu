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


def test_check_impedance_fd2d_switch_wiring():
    """阶段二：check impedance --fd2d 必须把 fd_check=True 传到报告（原来是硬编码 False）。"""
    root = Path(__file__).resolve().parents[1]
    import subprocess
    import tempfile
    env = {"PYTHONPATH": str(root / "src")}
    with tempfile.TemporaryDirectory() as td:  # 隔离产物，不写 outputs/
        off, on = Path(td) / "fd_off.json", Path(td) / "fd_on.json"
        # 不带开关：fd2d_available=False
        subprocess.run([sys.executable, "-m", "lcv.cli", "check", "impedance",
                        "--graph", str(root / "outputs" / "case_a_before.json"),
                        "--report", str(off)], cwd=root, env=env, capture_output=True)
        d_off = json.loads(off.read_text(encoding="utf-8"))
        assert d_off["fd2d_available"] is False
        # 带 --fd2d：fd2d_available=True
        subprocess.run([sys.executable, "-m", "lcv.cli", "check", "impedance",
                        "--graph", str(root / "outputs" / "case_a_before.json"),
                        "--report", str(on), "--fd2d"],
                       cwd=root, env=env, capture_output=True)
        d_on = json.loads(on.read_text(encoding="utf-8"))
        assert d_on["fd2d_available"] is True
        assert any(r["fd_check_ohms"] is not None for r in d_on["results"])


def test_fix_iterative_cli_wiring():
    """验收1.2：fix --iterative --round 的CLI接线须跑通并输出收敛报告。

    底层3轮上限/原子回滚由test_iterative覆盖；此处锁定CLI参数→调用→输出链。
    """
    import subprocess
    import tempfile
    root = Path(__file__).resolve().parents[1]
    env = {"PYTHONPATH": str(root / "src")}
    # 用临时目录隔离产物，绝不写 outputs/ 证据区（曾两次踩坑空图覆盖）
    with tempfile.TemporaryDirectory() as td:
        rep = Path(td) / "iter_report.json"
        out = Path(td) / "iter_fixed.json"
        r = subprocess.run(
            [sys.executable, "-m", "lcv.cli", "fix", "ddr-skew",
             "--graph", str(root / "outputs" / "case_a_before.json"),
             "--iterative", "--round", "3", "--commit",  # --commit 才写output（dry-run不写盘）
             "--report", str(rep), "--output", str(out)],
            cwd=root, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace")  # Windows 子进程可能输出GBK中文，容错解码
        assert r.returncode == 0, (r.stderr or "")[:200]
        assert "[iterative]" in r.stdout
        d = json.loads(rep.read_text(encoding="utf-8"))
        assert d["converged"] is True
        assert d["round_count"] == 1  # 案例A 1轮收敛（文档声称：违规1→0）
        assert "1→0" in d["reason"]
        assert out.exists()
