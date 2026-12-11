"""CLI 默认路径跨工作目录可用性回归。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.cli import DEFAULT_OUT  # noqa: E402


def test_default_out_is_absolute_and_exists():
    """默认 outputs 为仓库内绝对路径，从任意工作目录都能定位。"""
    assert DEFAULT_OUT.is_absolute(), DEFAULT_OUT
    assert (DEFAULT_OUT / "case_a_before.json").exists()
    assert (DEFAULT_OUT / "check_ddr-skew.json").exists()
