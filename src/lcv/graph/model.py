"""语义图数据模型：一次构图、多求解器共享的中间表示。

设计原则：
1. 确定性序列化 —— 同一语义图永远产出同一 canonical JSON，用于快照哈希与网表等价核验。
2. 坐标单位统一为 mil（EDA API 实测结论）；换算 1 mm = 39.3701 mil。
3. 图元保留原始 id，支持修复后的图反向定位 EDA 图元写回。
4. 不依赖 EDA 客户端即可构造（便于离线测试与故障注入）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
import hashlib
import json
import math

MIL_PER_MM = 39.37007874015748


def _r(v: float, n: int = 6) -> float:
    """canonical 数值统一：强制 float，避免 int/float 的 JSON 表示差异影响哈希。"""
    return float(round(float(v), n))


def mm_to_mil(v: float) -> float:
    return v * MIL_PER_MM


def mil_to_mm(v: float) -> float:
    return v / MIL_PER_MM


# ---------------------------------------------------------------------------
# 层叠模型
# ---------------------------------------------------------------------------

@dataclass
class Material:
    """介质材料。"""
    name: str
    er: float
    loss_tangent: float = 0.0


@dataclass
class Layer:
    """单层（signal / plane / dielectric / mask / outline）。

    thickness 单位 mil；信号层表示铜厚，介质层表示介质厚度。
    """
    id: int
    name: str
    kind: str
    thickness: float = 0.0
    material: Optional[Material] = None
    copper_oz: float = 0.0


@dataclass
class Stackup:
    """层叠结构，layers 自顶向下，index 0 为顶层。"""
    layers: list[Layer] = field(default_factory=list)
    board_thickness_mm: float = 1.6
    reference_impedance_ohms: Optional[float] = None  # 板厂叠层表对标值

    def signal_layers(self) -> list[Layer]:
        return [L for L in self.layers if L.kind == "signal"]

    def plane_layers(self) -> list[Layer]:
        return [L for L in self.layers if L.kind == "plane"]

    def layer_by_id(self, layer_id: int) -> Optional[Layer]:
        return next((L for L in self.layers if L.id == layer_id), None)

    def adjacent_plane(self, signal_layer_id: int) -> Optional[Layer]:
        """返回信号层最近的参考平面层（向上/下搜索，取最近）。"""
        idx = next((i for i, L in enumerate(self.layers) if L.id == signal_layer_id), None)
        if idx is None:
            return None
        for i in range(idx - 1, -1, -1):
            if self.layers[i].kind == "plane":
                return self.layers[i]
        for i in range(idx + 1, len(self.layers)):
            if self.layers[i].kind == "plane":
                return self.layers[i]
        return None

    def canonical(self) -> dict[str, Any]:
        return {
            "board_thickness_mm": _r(self.board_thickness_mm),
            "reference_impedance_ohms": (_r(self.reference_impedance_ohms)
                                         if self.reference_impedance_ohms is not None else None),
            "layers": [
                {"id": L.id, "name": L.name, "kind": L.kind,
                 "thickness": _r(L.thickness),
                 "material": ({"name": L.material.name, "er": _r(L.material.er),
                               "loss_tangent": _r(L.material.loss_tangent)}
                              if L.material else None),
                 "copper_oz": _r(L.copper_oz)}
                for L in self.layers
            ],
        }


# ---------------------------------------------------------------------------
# 图元
# ---------------------------------------------------------------------------

@dataclass
class Component:
    ref: str
    footprint: str = ""
    value: str = ""
    x: float = 0.0
    y: float = 0.0
    rotation: float = 0.0
    layer: int = 1
    pins: list["Pin"] = field(default_factory=list)


@dataclass
class Pin:
    number: str
    net: str
    x: float
    y: float
    pad_diameter: float = 0.0
    drill: float = 0.0


@dataclass
class Net:
    name: str
    net_class: str = "default"
    is_differential: bool = False
    diff_pair: str = ""
    members: list[str] = field(default_factory=list)


@dataclass
class Track:
    """走线段。坐标 mil，width 线宽 mil。"""
    id: str
    net: str
    layer: int
    x1: float
    y1: float
    x2: float
    y2: float
    width: float = 10.0
    locked: bool = False

    def length(self) -> float:
        return math.hypot(self.x2 - self.x1, self.y2 - self.y1)

    def bbox(self) -> tuple[float, float, float, float]:
        return (min(self.x1, self.x2), min(self.y1, self.y2),
                max(self.x1, self.x2), max(self.y1, self.y2))


@dataclass
class Via:
    id: str
    net: str
    x: float
    y: float
    diameter: float
    drill: float
    start_layer: int = 1
    end_layer: int = 2
    locked: bool = False


@dataclass
class Pour:
    """覆铜边框。polygon 为扁平坐标 [x0,y0,x1,y1,...]，mil。"""
    id: str
    net: str
    layer: int
    polygon: list[float]
    priority: int = 0
    fill_method: str = "solid"
    locked: bool = False

    def points(self) -> list[tuple[float, float]]:
        return list(zip(self.polygon[0::2], self.polygon[1::2]))

    def area(self) -> float:
        """鞋带公式，mil^2。"""
        pts = self.points()
        if len(pts) < 3:
            return 0.0
        s = 0.0
        for i, (x1, y1) in enumerate(pts):
            x2, y2 = pts[(i + 1) % len(pts)]
            s += x1 * y2 - x2 * y1
        return abs(s) / 2.0

    def bbox(self) -> tuple[float, float, float, float]:
        xs, ys = self.polygon[0::2], self.polygon[1::2]
        return (min(xs), min(ys), max(xs), max(ys))


# ---------------------------------------------------------------------------
# 语义图
# ---------------------------------------------------------------------------

@dataclass
class SemanticGraph:
    """一次构图的核心对象。"""
    name: str
    stackup: Stackup
    components: list[Component] = field(default_factory=list)
    nets: list[Net] = field(default_factory=list)
    tracks: list[Track] = field(default_factory=list)
    vias: list[Via] = field(default_factory=list)
    pours: list[Pour] = field(default_factory=list)
    outline: list[float] = field(default_factory=list)  # 板框多边形，mil
    source: str = "cli"  # cli | eprj3 | synth
    meta: dict[str, Any] = field(default_factory=dict)

    _by_id: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)
    _index_built: bool = field(default=False, repr=False, compare=False)

    def build_index(self) -> None:
        if self._index_built:
            return
        self._by_id = {item.id: item for coll in (self.tracks, self.vias, self.pours) for item in coll}
        self._index_built = True

    def get_primitive(self, primitive_id: str) -> Optional[Any]:
        self.build_index()
        return self._by_id.get(primitive_id)

    # ---- 查询 ----
    def tracks_of_net(self, net: str) -> list[Track]:
        return [t for t in self.tracks if t.net == net]

    def vias_of_net(self, net: str) -> list[Via]:
        return [v for v in self.vias if v.net == net]

    def pours_of_net(self, net: str) -> list[Pour]:
        return [p for p in self.pours if p.net == net]

    def component(self, ref: str) -> Optional[Component]:
        return next((c for c in self.components if c.ref == ref), None)

    def net_names(self) -> list[str]:
        return sorted({n.name for n in self.nets})

    def total_track_length(self, layer: Optional[int] = None, net: Optional[str] = None) -> float:
        return sum(t.length() for t in self.tracks
                   if (layer is None or t.layer == layer) and (net is None or t.net == net))

    def total_pour_area(self, layer: Optional[int] = None) -> float:
        return sum(p.area() for p in self.pours if layer is None or p.layer == layer)

    def metrics(self) -> dict[str, Any]:
        """双通道构图比对的 5 项指标。"""
        return {
            "component_count": len(self.components),
            "net_count": len(self.net_names()),
            "track_total_length_mil": round(self.total_track_length(), 3),
            "pour_total_area_mil2": round(self.total_pour_area(), 3),
            "via_count": len(self.vias),
        }

    # ---- 切片 ----
    def slice_by_net(self, nets: Iterable[str]) -> "SemanticGraph":
        wanted = set(nets)
        import copy
        comps = []
        for c in self.components:
            pins = [copy.copy(p) for p in c.pins if p.net in wanted]
            if pins:
                nc = copy.copy(c)
                nc.pins = pins
                comps.append(nc)
        return SemanticGraph(
            name=f"{self.name}#net", stackup=self.stackup, components=comps,
            nets=[n for n in self.nets if n.name in wanted],
            tracks=[t for t in self.tracks if t.net in wanted],
            vias=[v for v in self.vias if v.net in wanted],
            pours=[p for p in self.pours if p.net in wanted],
            outline=self.outline, source=self.source,
            meta={"slice": "net", "nets": sorted(wanted)},
        )

    def slice_by_layer(self, layers: Iterable[int]) -> "SemanticGraph":
        wanted = set(layers)
        return SemanticGraph(
            name=f"{self.name}#layer", stackup=self.stackup,
            components=[c for c in self.components if c.layer in wanted],
            nets=self.nets,
            tracks=[t for t in self.tracks if t.layer in wanted],
            vias=[v for v in self.vias if v.start_layer in wanted or v.end_layer in wanted],
            pours=[p for p in self.pours if p.layer in wanted],
            outline=self.outline, source=self.source,
            meta={"slice": "layer", "layers": sorted(wanted)},
        )

    def slice_by_region(self, x1: float, y1: float, x2: float, y2: float) -> "SemanticGraph":
        """矩形区域切片（mil），以图元中心/包围盒中心判定。"""
        ax, bx = min(x1, x2), max(x1, x2)
        ay, by = min(y1, y2), max(y1, y2)

        def inside(x: float, y: float) -> bool:
            return ax <= x <= bx and ay <= y <= by

        def bbox_center(b: tuple[float, float, float, float]) -> tuple[float, float]:
            return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)

        return SemanticGraph(
            name=f"{self.name}#region", stackup=self.stackup,
            components=[c for c in self.components if inside(c.x, c.y)],
            nets=self.nets,
            tracks=[t for t in self.tracks if inside(*((t.x1 + t.x2) / 2, (t.y1 + t.y2) / 2))],
            vias=[v for v in self.vias if inside(v.x, v.y)],
            pours=[p for p in self.pours if inside(*bbox_center(p.bbox()))],
            outline=self.outline, source=self.source,
            meta={"slice": "region", "bbox": [ax, ay, bx, by]},
        )

    # ---- 序列化与哈希 ----
    def canonical(self) -> dict[str, Any]:
        """确定性表示：图元按 id 排序，字段固定顺序。"""
        return {
            "name": self.name,
            "stackup": self.stackup.canonical(),
            "components": [
                {"ref": c.ref, "x": _r(c.x, 6), "y": _r(c.y, 6),
                 "layer": c.layer, "rotation": _r(c.rotation, 6),
                 "footprint": c.footprint, "value": c.value,
                 "pins": [
                     {"number": p.number, "net": p.net, "x": _r(p.x, 6),
                      "y": _r(p.y, 6), "pad_diameter": _r(p.pad_diameter, 6),
                      "drill": _r(p.drill, 6)}
                     for p in sorted(c.pins, key=lambda p: (p.number, p.net))
                 ]}
                for c in sorted(self.components, key=lambda c: c.ref)
            ],
            "nets": [
                {"name": n.name, "net_class": n.net_class,
                 "is_differential": n.is_differential, "diff_pair": n.diff_pair,
                 "members": sorted(n.members)}
                for n in sorted(self.nets, key=lambda n: n.name)
            ],
            "tracks": [
                {"id": t.id, "net": t.net, "layer": t.layer,
                 "start": [_r(t.x1, 6), _r(t.y1, 6)],
                 "end": [_r(t.x2, 6), _r(t.y2, 6)],
                 "width": _r(t.width, 6), "locked": t.locked}
                for t in sorted(self.tracks, key=lambda t: t.id)
            ],
            "vias": [
                {"id": v.id, "net": v.net,
                 "x": _r(v.x, 6), "y": _r(v.y, 6),
                 "diameter": _r(v.diameter, 6), "drill": _r(v.drill, 6),
                 "layers": [v.start_layer, v.end_layer], "locked": v.locked}
                for v in sorted(self.vias, key=lambda v: v.id)
            ],
            "pours": [
                {"id": p.id, "net": p.net, "layer": p.layer,
                 "polygon": [_r(x, 6) for x in p.polygon],
                 "priority": p.priority, "fill_method": p.fill_method, "locked": p.locked}
                for p in sorted(self.pours, key=lambda p: p.id)
            ],
        }

    def to_json(self, indent: Optional[int] = None) -> str:
        return json.dumps(self.canonical(), ensure_ascii=False, indent=indent, sort_keys=True)

    def hash(self) -> str:
        """语义图哈希：快照与等价核验核心。"""
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()

    def netlist_signature(self) -> str:
        """网表等价签名：仅器件-引脚-网络映射，忽略几何。"""
        payload = {
            "components": [
                {"ref": c.ref, "pins": [{"number": p.number, "net": p.net}
                                        for p in sorted(c.pins, key=lambda p: p.number)]}
                for c in sorted(self.components, key=lambda c: c.ref)
            ],
            "nets": sorted(self.net_names()),
        }
        s = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(s.encode("utf-8")).hexdigest()
