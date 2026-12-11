"""CLI 错误路径契约回归（阶段5第3轮）：友好错误码，不抛裸 traceback。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.cli import main  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _capture(argv):
    import contextlib
    import io
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = main(argv)
    return code, err.getvalue()


def test_missing_file_error_code():
    code, err = _capture(["check", "ddr-skew", "--graph", str(ROOT / "outputs" / "NO_SUCH.json")])
    assert code == 2
    assert "E001" in err and "文件不存在" in err
    assert "Traceback" not in err


def test_bad_json_error_code():
    bad = ROOT / "outputs" / "bad_cli.json"
    bad.write_text("not json", encoding="utf-8")
    code, err = _capture(["check", "ddr-skew", "--graph", str(bad)])
    assert code == 3
    assert "E002" in err and "JSON" in err
    assert "Traceback" not in err
    bad.unlink(missing_ok=True)


def test_normal_path_returns_zero():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        report = str(Path(td) / "cli_ok.json")
        code, err = _capture(["check", "ddr-skew",
                              "--graph", str(ROOT / "outputs" / "case_a_before.json"),
                              "--report", report])
        assert code == 0
        assert "E001" not in err and "E002" not in err
        assert Path(report).exists()


def test_rollback_output_is_honest():
    """rollback CLI 不得声称能恢复完整图（快照只存哈希/指标）。"""
    import sys
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "src" / "lcv" / "cli.py").read_text(encoding="utf-8")
    assert "not full graph" in src
    assert "rollback point verified" in src
    assert "restore via" not in src  # 旧误导文案不得回来


def test_cli_bad_input_exit_codes():
    """所有命令对不存在文件必须返回非零退出码（CI/脚本依赖此契约）。"""
    import os
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    missing = "outputs/_definitely_missing_file.json"
    for cmd in (["check", "ddr-skew", "--graph", missing],
                ["fix", "ddr-skew", "--graph", missing, "--commit"],
                ["diff", missing, missing],
                ["graph", "build", missing]):
        r = subprocess.run([sys.executable, "-m", "lcv.cli"] + cmd,
                           cwd=root, env=env, capture_output=True)
        assert r.returncode != 0, (cmd, r.returncode, r.stdout.decode()[:120])


def test_solver_rejects_invalid_geometry():
    """求解器对非物理几何（零宽/负er/零gap）必须抛 ValueError 而非静默返回垃圾。"""
    from lcv.solvers.impedance import microstrip_z0, stripline_z0, cpw_z0
    for fn, args in ((microstrip_z0, (0, 1.6, 4.5)),
                     (microstrip_z0, (1, 1.6, -1)),
                     (stripline_z0, (0, 1.6, 4.5)),
                     (cpw_z0, (1, 0, 1.6, 4.5))):
        try:
            fn(*args)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{fn.__name__}{args} 未拒绝非物理输入")
