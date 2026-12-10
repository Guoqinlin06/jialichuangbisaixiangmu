"""确定性复现回归（阶段5第2轮）：同图不同构造顺序/不同会话 → hash 一致。

防止未来有人往 canonical() 里加未排序 dict、时间戳、路径等破坏确定性的字段。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import (  # noqa: E402
    SemanticGraph, Stackup, Layer, Material, Track, Via, Net, Component, Pin,
)


def _g(order: int = 0):
    st = Stackup(layers=[Layer(1, "L", "signal", 1.6, Material("FR4", 4.5))])
    g = SemanticGraph("det", st)
    g.nets = [Net("N1"), Net("N2")]
    a = Track("t_a", "N1", 1, 0, 0, 100, 0, 8)
    b = Track("t_b", "N2", 1, 0, 100, 100, 100, 8)
    g.tracks = [a, b] if order == 0 else [b, a]  # 不同插入顺序
    g.vias = [Via("v1", "N1", 50, 0, 24, 12), Via("v2", "N2", 50, 100, 24, 12)]
    if order:
        g.vias.reverse()
    return g


def test_hash_stable_across_insertion_order():
    assert _g(0).hash() == _g(1).hash()


def test_hash_stable_across_json_roundtrip():
    import json
    from lcv.graph.builder import graph_from_json
    g = _g()
    g2 = graph_from_json(json.loads(g.to_json()))
    assert g.hash() == g2.hash()


def test_netlist_signature_ignores_geometry():
    g = _g()
    sig = g.netlist_signature()
    g.tracks[0].x1 += 500  # 几何变化不影响网表签名
    assert g.netlist_signature() == sig


def test_si_noise_deterministic_across_calls():
    from lcv.solvers.si import eye_diagram, prbs7
    h = [0.1, 0.6, 0.3] + [0.0] * 13
    bits = prbs7(128)
    a = eye_diagram(h, bits, noise_v=0.1, seed=123)
    b = eye_diagram(h, bits, noise_v=0.1, seed=123)
    assert a == b
