"""语义图构建器：CLI 通道（已实测）+ 合成通道（测试/故障注入）。

CLI 通道调用 lceda-pro invoke 执行 probe/export_graph.js，把 EDA 图元导出为
统一 JSON，再解析为 SemanticGraph。所有 API 调用签名来自阶段 1 实测存档。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional

from .model import (
    Component, Layer, Material, Net, Pin, Pour, SemanticGraph, Stackup, Track, Via,
)


class EDAUnavailableError(RuntimeError):
    """EDA 客户端或 lceda-pro 不可用。"""


def find_probe_script(name: str = "export_graph.js") -> Path:
    """定位 probe/ 下的 JS 脚本。

    __file__ = src/lcv/graph/builder.py → parents[3] 为项目根。
    也兼容 pip 安装后的包内 scripts/ 布局。
    """
    here = Path(__file__).resolve()
    candidates = [
        here.parents[3] / "probe" / name,
        here.parents[1] / "scripts" / name,
        Path.cwd() / "probe" / name,
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(f"{name} not found in: {[str(c) for c in candidates]}")


def find_export_script() -> Path:
    """定位 export_graph.js（保留旧 API 名）。"""
    return find_probe_script("export_graph.js")


def run_invoke(session: str, code_file: Path, timeout_ms: int = 120000) -> dict[str, Any]:
    """调用 lceda-pro invoke，返回解析后的 JSON envelope。

    ok:true 仅代表代码执行成功，业务结果需检查 value.ok。
    """
    if shutil.which("lceda-pro") is None:
        raise EDAUnavailableError("lceda-pro not found in PATH")
    cmd = ["lceda-pro", "invoke", "--session", session,
           "--code-file", str(code_file), "--timeout", str(timeout_ms)]
    # Windows 下 stdout 带 electron 噪音行，逐行找首个 JSON 对象
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in proc.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    raise EDAUnavailableError(
        f"lceda-pro invoke produced no JSON (exit={proc.returncode}): "
        f"stdout={proc.stdout[:500]!r} stderr={proc.stderr[:500]!r}"
    )


def graph_from_json(raw: dict[str, Any]) -> SemanticGraph:
    """把 export_graph.js 的输出解析为 SemanticGraph。"""
    # 层叠
    st_raw = raw.get("stackup") or {}
    layers = []
    for L in st_raw.get("layers") or []:
        mat = L.get("material")
        material = Material(mat["name"], float(mat.get("er", 4.5)),
                            float(mat.get("loss_tangent", 0.0))) if mat else None
        layers.append(Layer(
            id=int(L["id"]), name=str(L.get("name", f"L{L['id']}")),
            kind=str(L.get("kind", "signal")), thickness=float(L.get("thickness", 0.0)),
            material=material, copper_oz=float(L.get("copper_oz", 0.0)),
        ))
    stackup = Stackup(
        layers=layers,
        board_thickness_mm=float(st_raw.get("board_thickness_mm", 1.6)),
        reference_impedance_ohms=st_raw.get("reference_impedance_ohms"),
    )

    # 网络
    nets = []
    for n in raw.get("nets") or []:
        # 差分对/成员字段必须往返保留（阶段5第4轮发现丢失）
        nets.append(Net(
            name=str(n["name"]),
            net_class=str(n.get("net_class", "default")),
            is_differential=bool(n.get("is_differential", False)),
            diff_pair=str(n.get("diff_pair") or ""),
            members=list(n.get("members") or []),
        ))

    # 器件与引脚
    components = []
    for c in raw.get("components") or []:
        pins = [Pin(number=str(p.get("number", "")), net=str(p.get("net", "")),
                    x=float(p.get("x", 0)), y=float(p.get("y", 0)),
                    pad_diameter=float(p.get("pad_diameter", 0)),
                    drill=float(p.get("drill", 0)))
                for p in c.get("pins") or []]
        components.append(Component(
            ref=str(c.get("ref", "")), footprint=str(c.get("footprint", "")),
            value=str(c.get("value", "")), x=float(c.get("x", 0)), y=float(c.get("y", 0)),
            rotation=float(c.get("rotation", 0)), layer=int(c.get("layer", 1)), pins=pins,
        ))

    # 走线 / 过孔 / 铜皮
    # 兼容两种坐标表示：export_graph.js 用 x1/y1/x2/y2；canonical JSON 用 start/end 数组
    tracks = []
    for t in raw.get("tracks") or []:
        start = t.get("start")
        end = t.get("end")
        if isinstance(start, (list, tuple)) and isinstance(end, (list, tuple)):
            x1, y1 = float(start[0]), float(start[1])
            x2, y2 = float(end[0]), float(end[1])
        else:
            x1 = float(t.get("x1", 0)); y1 = float(t.get("y1", 0))
            x2 = float(t.get("x2", 0)); y2 = float(t.get("y2", 0))
        tracks.append(Track(
            id=str(t["id"]), net=str(t.get("net", "")), layer=int(t.get("layer", 1)),
            x1=x1, y1=y1, x2=x2, y2=y2,
            width=float(t.get("width", 10)), locked=bool(t.get("locked", False)),
        ))
    vias = []
    for v in raw.get("vias") or []:
        layers = v.get("layers") or []
        sl = int(layers[0]) if len(layers) >= 1 else int(v.get("start_layer", 1))
        el = int(layers[1]) if len(layers) >= 2 else int(v.get("end_layer", 2))
        vias.append(Via(
            id=str(v["id"]), net=str(v.get("net", "")),
            x=float(v.get("x", 0)), y=float(v.get("y", 0)),
            diameter=float(v.get("diameter", 24)), drill=float(v.get("drill", 12)),
            start_layer=sl, end_layer=el, locked=bool(v.get("locked", False)),
        ))
    pours = [Pour(id=str(p["id"]), net=str(p.get("net", "")), layer=int(p.get("layer", 1)),
                  polygon=[float(x) for x in p.get("polygon") or []],
                  priority=int(p.get("priority", 0)),
                  fill_method=str(p.get("fill_method", "solid")),
                  locked=bool(p.get("locked", False)))
             for p in raw.get("pours") or []]

    outline = [float(x) for x in raw.get("outline") or []]
    return SemanticGraph(
        name=str(raw.get("name", "untitled")), stackup=stackup, components=components,
        nets=nets, tracks=tracks, vias=vias, pours=pours, outline=outline,
        source=str(raw.get("source", "cli")), meta=dict(raw.get("meta") or {}),
    )


def build_from_cli(session: str, *, save_raw: Optional[Path] = None,
                   script: Optional[Path] = None) -> SemanticGraph:
    """CLI 通道构图：调 export_graph.js → 解析 SemanticGraph。"""
    script = script or find_export_script()
    envelope = run_invoke(session, script)
    if not envelope.get("ok"):
        raise EDAUnavailableError(f"invoke envelope not ok: {envelope.get('error')}")
    value = envelope.get("value") or {}
    if not value.get("ok"):
        raise RuntimeError(f"export_graph.js business failure: {value.get('error')!r}")
    raw = value.get("graph")
    if not isinstance(raw, dict):
        raise RuntimeError(f"export_graph.js returned no graph: {value!r}")
    if save_raw:
        save_raw.parent.mkdir(parents=True, exist_ok=True)
        save_raw.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    return graph_from_json(raw)


def build_from_file(path: Path) -> SemanticGraph:
    """从已导出的 JSON 构图（离线/CI 用）。"""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return graph_from_json(raw)
