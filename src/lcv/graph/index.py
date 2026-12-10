"""空间索引：R-tree 优先，纯 Python 网格退化兜底。

用途：按需切片时快速定位"某区域内的走线/过孔/铜皮"，避免全量遍历 O(n)。
两种实现对上层接口一致，CI 环境即使没装 rtree 也能跑。
"""

from __future__ import annotations

from typing import Any, Iterable, Iterator

from .model import Pour, SemanticGraph, Track, Via

BBox = tuple[float, float, float, float]  # x1,y1,x2,y2


class _GridIndex:
    """纯 Python 网格退化索引。"""
    def __init__(self, cell: float = 200.0):
        self.cell = cell
        self._cells: dict[tuple[int, int], list[Any]] = {}
        self._items: list[tuple[BBox, Any]] = []

    def insert(self, bbox: BBox, item: Any) -> None:
        self._items.append((bbox, item))
        x1, y1, x2, y2 = bbox
        for gx in range(int(x1 // self.cell), int(x2 // self.cell) + 1):
            for gy in range(int(y1 // self.cell), int(y2 // self.cell) + 1):
                self._cells.setdefault((gx, gy), []).append(item)

    def query(self, bbox: BBox) -> list[Any]:
        x1, y1, x2, y2 = bbox
        seen: set[int] = set()
        out = []
        for gx in range(int(x1 // self.cell), int(x2 // self.cell) + 1):
            for gy in range(int(y1 // self.cell), int(y2 // self.cell) + 1):
                for item in self._cells.get((gx, gy), []):
                    if id(item) in seen:
                        continue
                    seen.add(id(item))
                    out.append(item)
        return out

    def __len__(self) -> int:
        return len(self._items)


class _RTreeIndex:
    """rtree 库实现。"""
    def __init__(self):
        from rtree import index as rtree_index  # noqa: import guarded by caller
        p = rtree_index.Property()
        p.dimension = 2
        self.idx = rtree_index.Index(properties=p)
        self._n = 0

    def insert(self, bbox: BBox, item: Any) -> None:
        self.idx.insert(self._n, bbox, obj=item)
        self._n += 1

    def query(self, bbox: BBox) -> list[Any]:
        return list(self.idx.intersection(bbox, objects="raw"))

    def __len__(self) -> int:
        return self._n


class SpatialIndex:
    """统一空间索引门面。"""

    def __init__(self, use_rtree: bool | None = None, cell: float = 200.0):
        if use_rtree is None:
            try:
                import rtree  # noqa: F401
                use_rtree = True
            except Exception:
                use_rtree = False
        self._impl = _RTreeIndex() if use_rtree else _GridIndex(cell=cell)
        self.backend = "rtree" if use_rtree else "grid"

    def insert(self, bbox: BBox, item: Any) -> None:
        self._impl.insert(bbox, item)

    def query(self, bbox: BBox) -> list[Any]:
        return self._impl.query(bbox)

    def __len__(self) -> int:
        return len(self._impl)


def build_index(graph: SemanticGraph, backend: str = "auto") -> SpatialIndex:
    """为语义图的走线/过孔/铜皮建立空间索引。"""
    use_rtree: bool | None
    if backend == "rtree":
        use_rtree = True
    elif backend == "grid":
        use_rtree = False
    else:
        use_rtree = None
    si = SpatialIndex(use_rtree=use_rtree)
    for t in graph.tracks:
        si.insert(t.bbox(), t)
    for v in graph.vias:
        si.insert((v.x, v.y, v.x, v.y), v)
    for p in graph.pours:
        si.insert(p.bbox(), p)
    return si


def query_region(index: SpatialIndex, bbox: BBox) -> dict[str, list[Any]]:
    """按类型分组返回区域内图元。"""
    out: dict[str, list[Any]] = {"tracks": [], "vias": [], "pours": []}
    for item in index.query(bbox):
        if isinstance(item, Track):
            out["tracks"].append(item)
        elif isinstance(item, Via):
            out["vias"].append(item)
        elif isinstance(item, Pour):
            out["pours"].append(item)
    return out
