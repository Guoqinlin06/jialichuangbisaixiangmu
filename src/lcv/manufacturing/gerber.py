"""RS-274X Gerber 与 Excellon 钻孔解析（纯 Python）。

只实现反向核验所需的子集：
  - 解析 %FSLAX45Y45*% 格式（4 整数 5 小数）、%MOMM/%MOIN 单位；
  - 解析 %ADDxxC/R/O...*% 孔径定义；
  - 提取 D03 flash（焊盘中心）、D01 draw（走线段）、D02 move；
  - 解析 Excellon 钻孔（Txx 刀具 + X/Y 坐标）。

坐标统一输出为 mil（1 mm = 39.3701 mil），与语义图一致。
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MIL_PER_MM = 39.37007874015748


@dataclass
class Flash:
    x: float  # mil
    y: float
    aperture: str
    diameter: float  # mil（圆孔径或矩形取较大边）


@dataclass
class Draw:
    x1: float
    y1: float
    x2: float
    y2: float
    aperture: str
    width: float  # mil


@dataclass
class Drill:
    x: float
    y: float
    diameter: float  # mil


@dataclass
class GerberLayer:
    name: str
    flashes: list[Flash]
    draws: list[Draw]
    drills: list[Drill]
    unit: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "unit": self.unit,
            "flash_count": len(self.flashes),
            "draw_count": len(self.draws),
            "drill_count": len(self.drills),
        }


def _parse_coord(token: str, decimals: int, integers: int, unit_scale: float) -> float:
    """解析 Gerber 坐标，如 X8933538（4整5小）→ 89.33538mm → mil。"""
    m = re.match(r"[XY](-?\d+)", token)
    if not m:
        raise ValueError(f"bad coord: {token}")
    digits = m.group(1)
    # 补零到 integer+decimals 位
    s = digits.zfill(integers + decimals)
    val = float(s[:-decimals] + "." + s[-decimals:]) if decimals else float(s)
    return val * unit_scale


def parse_gerber(text: str, name: str = "layer") -> GerberLayer:
    """解析 RS-274X 文本。"""
    # 格式与单位
    fs = re.search(r"%FSLAX(\d)(\d)Y(\d)(\d)\*%", text)
    int_digits, dec_digits = (int(fs.group(1)), int(fs.group(2))) if fs else (4, 5)
    # 单位：mm→mil 乘 39.37；inch→mil 乘 1000（阶段5第5轮修复：原 inch 分支为1.0，
    # 导致英制坐标与孔径缩小1000倍，制造核验完全失真）
    is_mm = "%MOMM" in text.replace(" ", "")
    unit_scale = MIL_PER_MM if is_mm else 1000.0
    unit = "mm" if is_mm else "inch"

    # 孔径表 Dxx → 直径(mil)
    apertures: dict[str, float] = {}
    for m in re.finditer(r"%ADD(\d+)([COR]),([\d.]+)(?:X([\d.]+))?\*%", text):
        code, shape, a1, a2 = m.group(1), m.group(2), float(m.group(3)), m.group(4)
        # C 圆 = a1；R/O 矩形取较大边
        d = a1 if shape == "C" else max(a1, float(a2) if a2 else a1)
        apertures[code] = d * unit_scale

    flashes: list[Flash] = []
    draws: list[Draw] = []
    x = y = 0.0
    cur_ap = ""
    # 逐指令解析（D01/D02/D03 + 可选坐标）
    for block in text.split("*"):
        b = block.strip()
        if not b:
            continue
        # 孔径选择
        dm = re.search(r"(?:G54)?D(\d+)", b)
        if dm and not re.search(r"D0[123]", b):
            code = dm.group(1)
            if int(code) >= 10:
                cur_ap = code
        # 坐标
        xs = re.search(r"X(-?\d+)", b)
        ys = re.search(r"Y(-?\d+)", b)
        nx = _parse_coord(xs.group(0), dec_digits, int_digits, unit_scale) if xs else x
        ny = _parse_coord(ys.group(0), dec_digits, int_digits, unit_scale) if ys else y
        op = re.search(r"D0([123])", b)
        if op:
            d = op.group(1)
            if d == "2":
                x, y = nx, ny
            elif d == "3":
                flashes.append(Flash(nx, ny, cur_ap, apertures.get(cur_ap, 0.0)))
                x, y = nx, ny
            elif d == "1":
                if (nx, ny) != (x, y):
                    draws.append(Draw(x, y, nx, ny, cur_ap, apertures.get(cur_ap, 0.0)))
                x, y = nx, ny
        elif xs or ys:
            # 无显式 D 的续行，按上一次操作（简化为 draw）
            if (nx, ny) != (x, y):
                draws.append(Draw(x, y, nx, ny, cur_ap, apertures.get(cur_ap, 0.0)))
            x, y = nx, ny
    return GerberLayer(name, flashes, draws, [], unit)


def parse_excellon(text: str, name: str = "drill") -> list[Drill]:
    """解析 Excellon 钻孔（公制 METRIC,LZ,0000.00000 或英制）。"""
    metric = "METRIC" in text.upper()
    scale = MIL_PER_MM if metric else 1000.0  # 英制 inch×1000=mil
    # 刀具表 TxxC直径
    tools: dict[str, float] = {}
    for m in re.finditer(r"T(\d+)C([\d.]+)", text):
        tools[m.group(1)] = float(m.group(2)) * scale
    drills: list[Drill] = []
    cur_tool = ""
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("T") and not line.startswith(";") and "C" not in line:
            cur_tool = line[1:].split()[0]
        elif line.startswith("X"):
            m = re.match(r"X(-?[\d.]+)Y(-?[\d.]+)", line)
            if m:
                drills.append(Drill(float(m.group(1)) * scale, float(m.group(2)) * scale,
                                    tools.get(cur_tool, 0.0)))
    return drills


def parse_gerber_file(path: Path) -> GerberLayer:
    return parse_gerber(Path(path).read_text(encoding="utf-8", errors="replace"), Path(path).name)
