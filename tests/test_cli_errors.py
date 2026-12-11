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
