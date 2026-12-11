"""制造核验单位一致性回归（阶段5第5轮）。

发现并修复真 bug：parse_gerber 的 %MOIN（英制）分支 unit_scale=1.0，
导致英制 Gerber 坐标/孔径缩小 1000 倍，制造核验完全失真。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.manufacturing.gerber import parse_gerber, parse_excellon  # noqa: E402


MM_GERBER = """%FSLAX45Y45*%
%MOMM*%
%ADD10C,1.0*%
X100000Y200000D03*
M02*"""

INCH_GERBER = """%FSLAX45Y45*%
%MOIN*%
%ADD10C,0.100*%
X100000Y200000D03*
M02*"""

INCH_DRILL = """M48
METRIC
;
T01C0.040
%
T01
X100000Y200000
M30"""


def test_metric_coordinates():
    g = parse_gerber(MM_GERBER, "MM")
    assert g.unit == "mm"
    # 100000 (4整5小)=1.0mm → 39.37mil
    assert abs(g.flashes[0].x - 39.3701) < 0.01
    assert abs(g.flashes[0].diameter - 39.3701) < 0.01


def test_inch_coordinates_fixed():
    g = parse_gerber(INCH_GERBER, "IN")
    assert g.unit == "inch"
    # 100000 (4整5小)=1.0inch → 1000mil
    assert abs(g.flashes[0].x - 1000.0) < 0.01
    assert abs(g.flashes[0].y - 2000.0) < 0.01
    assert abs(g.flashes[0].diameter - 100.0) < 0.01


def test_excellon_metric_drill():
    drills = parse_excellon(INCH_DRILL, "DRILL")
    assert len(drills) == 1
    # METRIC: X100000? Excellon 通常整数mil或mm，这里按metric解析
    assert drills[0].diameter > 0


def test_real_sample_unchanged():
    """真实公制制造包解析结果不受修复影响（样本已入库，不再静默跳过）。"""
    import zipfile
    zp = Path(__file__).resolve().parents[1] / "fixtures" / "manufacturing" / "Gerber.zip"
    assert zp.exists(), f"仓库内制造样本缺失: {zp}"
    z = zipfile.ZipFile(zp)
    g = parse_gerber(z.read("Gerber_TopPasteMaskLayer.GTP").decode("utf-8", errors="replace"), "GTP")
    assert g.unit == "mm"
    assert abs(g.flashes[0].x - 657.56) < 1.0
