"""阶段 2 核心回归测试：语义图 / 事务护栏 / 求解器 / 闭环。

运行：python -m pytest tests/test_core.py -q
"""

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    Component, Layer, Material, Net, Pin, Pour, SemanticGraph, Stackup, Track, Via,
)
from lcv.graph.builder import graph_from_json  # noqa: E402
from lcv.tx import Transaction, FixOp  # noqa: E402
from lcv.solvers.impedance import microstrip_z0  # noqa: E402
from lcv.solvers.returnpath import scan_return_path, inject_split_fault, point_in_polygon  # noqa: E402
from lcv.solvers.ddr import extract_byte_lanes, check_skew, fix_skew  # noqa: E402


def sample_graph():
    st = Stackup(layers=[
        Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5)),
        Layer(2, "GND1", "plane", 1.4, Material("FR4", 4.5)),
    ])
    g = SemanticGraph("t", st)
    g.nets = [Net("DQ0"), Net("DQS0"), Net("GND")]
    g.components = [Component("U1", pins=[Pin("1", "DQ0", 0, 0)])]
    g.tracks = [
        Track("t1", "DQ0", 1, 0, 0, 100, 0, 10),
        Track("t2", "DQ0", 1, 100, 0, 200, 0, 10),
    ]
    g.vias = [Via("v1", "GND", 50, 0, 24, 12)]
    g.pours = [Pour("p1", "GND", 2, [0, 0, 1000, 0, 1000, 1000, 0, 1000])]
    return g


def test_graph_hash_deterministic():
    g = sample_graph()
    assert g.hash() == copy.deepcopy(g).hash()


def test_graph_canonical_roundtrip():
    g = sample_graph()
    raw = json.loads(g.to_json())
    g2 = graph_from_json(raw)
    assert g.hash() == g2.hash(), "canonical JSON roundtrip must preserve hash"


def test_netlist_signature_ignores_geometry():
    g = sample_graph()
    sig = g.netlist_signature()
    g.tracks[0].width = 999
    assert g.netlist_signature() == sig


def test_slice_by_net():
    g = sample_graph()
    s = g.slice_by_net(["DQ0"])
    assert len(s.tracks) == 2
    assert s.net_names() == ["DQ0"]


def test_transaction_allows_safe_change():
    g = sample_graph()
    op = FixOp("widen", lambda x: setattr(x.get_primitive("t1"), "width", 20), ["t1"])
    tx = Transaction(g, locked_ids={"t2"}, require_drc=False)
    trial, rep = tx.dry_run([op])
    assert rep.ok and trial.get_primitive("t1").width == 20
    assert g.get_primitive("t1").width == 10, "original graph must be untouched"


def test_transaction_blocks_locked_change():
    g = sample_graph()
    op = FixOp("touch locked", lambda x: setattr(x.get_primitive("t2"), "width", 99))
    tx = Transaction(g, locked_ids={"t2"}, require_drc=False)
    _, rep = tx.dry_run([op])
    assert not rep.ok
    assert any(g.name == "locked_hash" and not g.passed for g in rep.guards)


def test_transaction_blocks_netlist_change():
    g = sample_graph()
    def break_net(x):
        x.components[0].pins[0].net = "OTHER"
    _, rep = Transaction(g, require_drc=False).dry_run([FixOp("net change", break_net)])
    assert not rep.ok
    assert any(g.name == "netlist_equiv" and not g.passed for g in rep.guards)


def test_point_in_polygon():
    square = [0, 0, 100, 0, 100, 100, 0, 100]
    assert point_in_polygon(50, 50, square)
    assert not point_in_polygon(150, 50, square)


def test_split_injection_detected():
    g = sample_graph()
    g.tracks = [Track("addr", "ADDR", 1, 100, 100, 900, 100, 6)]
    assert scan_return_path(g)["summary"]["split_count"] == 0
    gf = inject_split_fault(g, "ADDR", "addr", (400, 50), (600, 150))
    assert scan_return_path(gf)["summary"]["split_count"] == 1


def test_split_localization_matches_injection():
    """验收 2.2 字面：不仅识别跨分割，还要定位。

    注入缺口在 (400,50)-(600,150)（投影到走线 y=100 上约 x=400..600），
    检测的 split_start/split_end/net/track_id 应吻合；定位受采样步长离散化影响，
    按 200mil 合理容差断言（偏差公示已披露 ±25mil 采样边界误差）。
    """
    g = sample_graph()
    g.tracks = [Track("addr", "ADDR", 1, 100, 100, 900, 100, 6)]
    gf = inject_split_fault(g, "ADDR", "addr", (400, 50), (600, 150))
    sp = scan_return_path(gf)["splits"]
    assert len(sp) == 1
    s = sp[0]
    assert s["net"] == "ADDR" and s["track_id"] == "addr"
    assert s["split_start"][1] == 100.0  # 走线所在 y
    assert abs(s["split_start"][0] - 400) < 200
    assert abs(s["split_end"][0] - 600) < 200
    assert s["split_end"][0] > s["split_start"][0]
    assert s["length_mil"] > 0


def test_skew_fix_closes_violation():
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("ddr", st)
    g.nets = [Net("DQ0"), Net("DQS0")]
    g.tracks = [
        Track("dqs", "DQS0", 1, 0, 0, 1000, 0, 7),
        Track("dq0", "DQ0", 1, 0, 100, 300, 100, 7),
    ]
    lane = extract_byte_lanes(g)[0]
    before = check_skew(g, lane, threshold_ps=50)
    assert before.violations
    fixed = fix_skew(g, lane, before)
    after = check_skew(fixed, extract_byte_lanes(fixed)[0], threshold_ps=50)
    assert not after.violations
    assert after.margin_ps > before.margin_ps


def test_microstrip_reasonable():
    z, er = microstrip_z0(6 * 0.0254, 4 * 0.0254, 4.5)
    assert 40 < z < 90
    assert 2 < er < 4


def test_case_a_expected_counts_from_source():
    """验收 1.1：案例 A 建图后比对器件数/网络数（对照构造时的已知期望，非循环自比对）。

    期望来自 case_a.py 的显式构造：U1 控制器 + U2-U5 四颗 DDR = 5 器件；
    DQ0-DQ7 + DQS0/DM0/ADDR0/ADDR1/CLK/GND/VDD = 15 网络。
    """
    from lcv.cases.case_a import build_case_a
    g = build_case_a(variant="before")
    m = g.metrics()
    assert m["component_count"] == 5
    assert m["net_count"] == 15
    assert {c.ref for c in g.components} == {"U1", "U2", "U3", "U4", "U5"}
    assert {"DQ0", "DQS0", "CLK", "GND", "VDD"} <= set(g.net_names())


def test_stackup_roundtrip_preserved():
    """验收 1.1：层叠结构须在构图→序列化→重载往返中完整保留。"""
    from lcv.graph import build_from_file
    g = build_from_file(Path(__file__).resolve().parents[1] / "outputs" / "case_a_before.json")
    st = g.stackup
    assert len(st.layers) == 6
    assert [L.kind for L in st.layers].count("signal") == 4
    assert [L.kind for L in st.layers].count("plane") == 2
    assert st.board_thickness_mm == 1.6
    assert st.reference_impedance_ohms == 50.0
    # 前5层正常 FR4；L6 是案例 A 故意注入的叠层故障（er=3.6/FR4-wrong），
    # 往返必须原样保留这个错误，否则阻抗故障检出证据会丢失。
    assert all(L.material and L.material.name == "FR4" and L.material.er == 4.5
               for L in st.layers[:5])
    assert st.layers[5].material.name == "FR4-wrong" and st.layers[5].material.er == 3.6
    assert len(st.signal_layers()) == 4 and len(st.plane_layers()) == 2
    assert st.layer_by_id(1) is not None


def test_case_a_fixtures_data_integrity():
    """测试夹具数据自洽：所有图元引用都必须指向已定义的网络/层。

    夹具是全部案例的基线；若手工编辑引入悬空 net 引用或非法 layer，
    测试可能在不真实的数据上跑而全绿。此测试守护夹具完整性。
    """
    import json
    root = Path(__file__).resolve().parents[1]
    for name in ("case_a_before.json", "case_a_fixed.json"):
        p = root / "outputs" / name
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        nets = {n["name"] if isinstance(n, dict) else n for n in d.get("nets", [])}
        layers = {L["id"] for L in d.get("stackup", {}).get("layers", [])}
        assert nets, f"{name} 无网络"
        for key in ("tracks", "vias", "pours"):
            for x in d.get(key, []):
                net = x.get("net", "") if isinstance(x, dict) else ""
                assert not net or net in nets, f"{name} {key} 悬空 net={net}"
                layer = x.get("layer") if isinstance(x, dict) else None
                assert layer is None or layer in layers, f"{name} {key} 非法 layer={layer}"


def test_hash_semantic_sensitivity_all_primitives():
    """语义图 hash 必须对每类图元变化敏感（护栏/一致性的信任基石）。

    若 canonical() 漏序列化某类字段，两幅不同的图会 hash 相同，
    锁定哈希护栏与三形态一致性会静默失效。
    """
    import copy
    from lcv.graph import build_from_file
    root = Path(__file__).resolve().parents[1]
    base = build_from_file(root / "outputs" / "case_a_before.json")
    h0 = base.hash()
    assert base.components[1].pins  # 确保用有引脚的器件（U1 故意无引脚）

    mutations = [
        lambda g: setattr(g.tracks[0], "x1", g.tracks[0].x1 + 1),   # 走线几何
        lambda g: setattr(g.tracks[0], "width", g.tracks[0].width + 2),
        lambda g: g.tracks.append(copy.deepcopy(g.tracks[0])),       # 增走线
        lambda g: g.tracks.pop(),                                    # 删走线
        lambda g: setattr(g.vias[0], "x", g.vias[0].x + 1),          # 过孔
        lambda g: setattr(g.components[1], "ref", "CHANGED"),        # 器件
        lambda g: setattr(g.components[1].pins[0], "net", "CHANGED"),  # 引脚网络
        lambda g: setattr(g.stackup.layers[0], "thickness",          # 层叠
                          g.stackup.layers[0].thickness + 0.1),
    ]
    for i, mut in enumerate(mutations):
        g = copy.deepcopy(base)
        mut(g)
        assert g.hash() != h0, f"mutation#{i} 未改变 hash（hash 对该字段不敏感）"


def test_netlist_signature_ignores_geometry_but_tracks_netlist():
    """网表签名须忽略几何、但对器件/引脚/网络映射敏感。"""
    import copy
    from lcv.graph import build_from_file
    root = Path(__file__).resolve().parents[1]
    base = build_from_file(root / "outputs" / "case_a_before.json")
    n0 = base.netlist_signature()

    # 纯几何变化 → 签名不变
    g = copy.deepcopy(base)
    g.tracks[0].x1 += 100
    setattr(g.components[1], "x", g.components[1].x + 1)
    assert g.netlist_signature() == n0

    # 网表变化 → 签名必变
    g = copy.deepcopy(base)
    g.components[1].pins[0].net = "CHANGED"
    assert g.netlist_signature() != n0


def test_dist_point_to_segment_analytical():
    """点到线段距离（跨分割回流定位基础）：垂直投影/端点钳制/退化点解析解。"""
    from lcv.solvers.returnpath import dist_point_to_segment as dist
    cases = [
        ((5, 10, 0, 0, 10, 0), 10.0),            # 垂直投影
        ((-3, 4, 0, 0, 10, 0), 5.0),             # 投影落左外，钳到左端点
        ((13, 4, 0, 0, 10, 0), 5.0),             # 投影落右外，钳到右端点
        ((3, 4, 5, 5, 5, 5), 5 ** 0.5),          # 退化成点：√(2²+1²)=√5
        ((5, 0, 0, 0, 10, 0), 0.0),              # 点在线段上
    ]
    for args, expected in cases:
        assert abs(dist(*args) - expected) < 1e-9, (args, dist(*args), expected)


def test_locked_hash_fails_closed_on_missing_lock_id():
    """锁定 id 拼错/图元不存在时护栏必须失败，不得显示"全部不变"假通过。"""
    from lcv.tx import Transaction, FixOp
    sample = sample_graph()
    tx = Transaction(sample, locked_ids={"nonexistent_id"}, require_drc=False)
    _, rep = tx.dry_run([FixOp("noop", lambda x: None)])
    guard = next(g for g in rep.guards if g.name == "locked_hash")
    assert not guard.passed, "空锁定不得假通过"
    assert "未找到" in guard.detail


def test_grid_index_query_exact_intersection():
    """阶段二1.1：grid退化索引须只返回与查询框真正相交的图元（与rtree一致）。

    旧实现按覆盖cell收集后不做精确过滤，相邻cell中不相交的图元会被误返回。
    """
    from lcv.graph.index import SpatialIndex, build_index, query_region
    from lcv.graph.model import SemanticGraph, Stackup, Layer, Material, Track, Via

    # 直接测底层索引
    idx = SpatialIndex(use_rtree=False, cell=200)
    idx.insert((0, 0, 100, 100), "A")
    idx.insert((5000, 5000, 5100, 5100), "B")
    assert idx.query((150, 150, 250, 250)) == []  # A的bbox(0-100)与此框不相交
    assert idx.query((300, 300, 400, 400)) == []
    assert idx.query((50, 50, 150, 150)) == ["A"]  # 真正相交

    # 测公开API query_region
    st = Stackup(layers=[Layer(1, "L", "signal", 1.4, Material("FR4", 4.5))])
    g = SemanticGraph("t", st)
    g.tracks = [Track("t1", "N", 1, 0, 0, 100, 100, 6),
                Track("t2", "N", 1, 5000, 5000, 5100, 5100, 6)]
    g.vias = [Via("v1", "N", 10, 10, 24, 12)]
    gi = build_index(g, backend="grid")
    near = query_region(gi, (0, 0, 200, 200))
    assert {t.id for t in near["tracks"]} == {"t1"}
    assert {v.id for v in near["vias"]} == {"v1"}
    far = query_region(gi, (3000, 3000, 4000, 4000))
    assert far["tracks"] == [] and far["vias"] == []
