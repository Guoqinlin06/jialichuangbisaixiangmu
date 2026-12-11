"""离线构图通道（立项 EDA 接入的降级/交叉校验通道）。

立项原文：「CLI 主通道，.eprj3 离线为降级与交叉校验；双通道构图后比对
关键指标，超阈值拒绝写回。」

本模块用**制造包**作为完全独立于 EDA 客户端的第二数据源：
  - Gerber（GTL/GBL）→ 走线/焊盘几何、铜皮面积
  - Excellon 钻孔   → 过孔数
  - .enet 原理图网表 → 器件数、网络数（真实语义）
  - FlyingProbe     → 位号-引脚-网络-坐标（真实语义）

产出与 CLI 通道同构的指标（5 项）与一张 SemanticGraph，供双通道门禁比对。
无 .eprj3 样本时，制造包是最可靠、可复现的离线通道——如实标注来源。

坐标系：Gerber 与飞针均为 mil，语义图亦为 mil，无需换算。
"""

from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path
from typing import Any

from .graph.model import (  # noqa: F401
    Component, Layer, Material, Net, Pour, SemanticGraph, Stackup, Track, Via,
)
from .manufacturing.gerber import parse_gerber, parse_excellon
from .manufacturing.netlist import parse_schematic_netlist
from .manufacturing.flying_probe import parse_flying_probe_dict


def _read_zip_text(z: zipfile.ZipFile, suffix: str, *, prefer: str | None = None) -> str | None:
    names = [n for n in z.namelist() if n.upper().endswith(suffix.upper())]
    if not names:
        return None
    if prefer:
        hit = [n for n in names if prefer.lower() in n.lower()]
        if hit:
            names = hit
    return z.read(names[0]).decode("utf-8", errors="replace")


def _portable_path(p: str | Path) -> str:
    """把来源路径规范为可复现的相对形式（不含本机绝对路径）。

    offline_metrics.json 会披露 gerber_zip/schematic/flying_probe 路径；
    若写绝对路径，评审 clone 到别处重跑时字节不一致且泄露本地目录。
    优先相对当前工作目录，失败则退回纯文件名。
    """
    path = Path(p).resolve()
    # 基准=项目根（本文件 src/lcv/offline.py → parents[2]），而非 cwd；
    # 否则从子目录调用会得到不同相对路径，破坏字节确定性。
    root = Path(__file__).resolve().parents[2]
    for base in (root, Path.cwd().resolve()):
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            continue
    return path.name


def build_offline_from_package(gerber_zip: str | Path, enet_path: str | Path | None = None,
                               ) -> tuple[SemanticGraph, dict[str, Any]]:
    """从制造包离线构图，返回 (语义图, 来源披露)。

    语义图的走线来自 Gerber draw；过孔来自 Excellon；器件/网络来自 .enet；
    覆铜用 Gerber 铜层近似（面积由 flash/draw 包络估计，披露为近似）。
    来源路径统一规范化为相对形式，保证跨机器字节一致。
    """
    src: dict[str, Any] = {"channel": "manufacturing_offline",
                           "gerber_zip": _portable_path(gerber_zip)}
    z = zipfile.ZipFile(gerber_zip)

    g_layers = []
    for name in z.namelist():
        if name.upper().endswith((".GTL", ".GBL")):
            g_layers.append(parse_gerber(z.read(name).decode("utf-8", errors="replace"), name))
    src["copper_layers"] = [L.name for L in g_layers]

    # 钻孔（所有 plated 孔）
    drills = []
    drill_layers = []
    for name in z.namelist():
        if name.upper().endswith(".DRL"):
            drills.extend(parse_excellon(z.read(name).decode("utf-8", errors="replace"), name))
            drill_layers.append(name)
    src["drill_layers"] = drill_layers

    # 原理图网表（真实器件/网络语义）
    sch = None
    if enet_path and Path(enet_path).exists():
        sch = parse_schematic_netlist(enet_path)
        src["schematic"] = _portable_path(enet_path)
    else:
        src["schematic"] = None

    # 飞针测试点
    fp = None
    fp_name = next((n for n in z.namelist() if "FlyingProbe" in n and n.endswith(".json")), None)
    if fp_name:
        fp = parse_flying_probe_dict(json.loads(z.read(fp_name).decode("utf-8")),
                                     source=f"{_portable_path(gerber_zip)}::{fp_name}")
        src["flying_probe"] = fp["source"]

    # 构造语义图
    st = Stackup(layers=[Layer(1, "GTL", "signal", 1.6, Material("FR4", 4.5)),
                         Layer(2, "GBL", "signal", 1.6, Material("FR4", 4.5))])
    g = SemanticGraph("offline-manufacturing", st, source="offline")
    if sch:
        g.nets = [Net(n) for n in sch["networks"]]
        g.components = [Component(ref, "", c.get("value", ""), 0, 0)
                        for ref, c in sch["components"].items()]
    elif fp:
        g.nets = [Net(n) for n in fp["networks"]]
        g.components = [Component(ref, "", "", 0, 0) for ref in fp["components"]]

    # 走线：Gerber draw（过滤 G36 多边形微段噪声）
    tid = 0
    for L in g_layers:
        for d in L.draws:
            if d.width <= 0 and math.hypot(d.x2 - d.x1, d.y2 - d.y1) < 1:
                continue
            layer_idx = 1 if "TOP" in L.name.upper() or L.name.endswith("GTL") else 2
            g.tracks.append(Track(f"off_t{tid}", "", layer_idx,
                                  d.x1, d.y1, d.x2, d.y2, d.width or 6))
            tid += 1

    # 过孔：Excellon 钻孔
    g.vias = [Via(f"off_v{i}", "", v.x, v.y, v.diameter, v.diameter * 0.5)
              for i, v in enumerate(drills)]

    # 覆铜：用 Gerber flash/draw 的 bbox 近似（面积披露为近似）
    for i, L in enumerate(g_layers):
        pts = [(f.x, f.y) for f in L.flashes]
        pts += [(d.x1, d.y1) for d in L.draws] + [(d.x2, d.y2) for d in L.draws]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            g.pours.append(Pour(f"off_pour_{i}", "", i + 1,
                                [min(xs), min(ys), max(xs), min(ys),
                                 max(xs), max(ys), min(xs), max(ys)]))

    g.meta = {"offline_source": src, "approximation": {
        "pour_area": "Gerber 焊盘/走线包络近似，非真实覆铜多边形",
        "track_net": "Gerber draw 无网络名，走线 net 留空（语义来自 .enet/飞针）",
    }}
    return g, src
