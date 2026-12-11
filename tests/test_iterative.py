"""多轮迭代修复 + 3轮上限 + 原子回滚回归。"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.graph.model import SemanticGraph, Stackup, Layer, Track, Net  # noqa: E402
from lcv.tx import FixOp, Transaction  # noqa: E402
from lcv.iterative import iterative_fix, rollback_to_snapshot  # noqa: E402


def _g():
    g = SemanticGraph("iter", Stackup(layers=[Layer(1, "L", "signal", 1.4)]))
    g.nets = [Net("N")]
    g.tracks = [Track("t", "N", 1, 0, 0, 100, 0, 10)]
    return g


def test_converges_within_rounds():
    g = _g()
    state = {"v": 2}

    def detector(_):
        return state["v"]

    def fixer(graph):
        def apply(x):
            state["v"] -= 1
            x.tracks[0].width += 1  # 让图确实变化，验证哈希更新
        return [FixOp("step", apply)]

    rep = iterative_fix(g, detector, fixer, max_rounds=3)
    assert rep.ok and rep.converged
    assert len(rep.rounds) == 2
    assert rep.final_hash != rep.start_hash


def test_three_round_limit_and_atomic_rollback():
    g = _g()
    original_hash = g.hash()
    state = {"v": 10}

    def detector(_):
        return state["v"]

    def fixer(graph):
        def apply(x):
            state["v"] -= 1
        return [FixOp("step", apply)]

    rep = iterative_fix(g, detector, fixer, max_rounds=3)
    assert not rep.ok
    assert "上限" in rep.reason
    assert len(rep.rounds) == 3
    assert rep.rollback_performed
    assert rep.final_hash == original_hash  # 原子回滚哈希一致


def test_guard_failure_rolls_back():
    g = _g()
    original_hash = g.hash()

    def detector(_):
        return 1

    def fixer(_):
        return [FixOp("bad", lambda x: None)]

    def strict_tx(graph):
        class FakeTx:
            def __init__(self, g):
                self.g = g

            def dry_run(self, ops, round=1):
                import copy
                from lcv.tx import TxReport
                trial = copy.deepcopy(self.g)
                trial.tracks.append(Track("new", "N", 1, 0, 0, 1, 0, 5))
                return trial, TxReport(False, round, [], self.g.hash(),
                                        trial.hash(), {}, {}, [], None, "guard fail")
        return FakeTx(graph)

    rep = iterative_fix(g, detector, fixer, tx_factory=strict_tx, max_rounds=3)
    assert not rep.ok
    assert rep.rollback_performed
    assert rep.final_hash == original_hash


def test_rollback_snapshot_hash_match():
    g = _g()
    r = rollback_to_snapshot(g, g.hash())
    assert r["ok"] and r["verified"]


def test_rollback_rejects_short_hash_prefix():
    """回滚哈希校验：短前缀（<8位）不得匹配，否则回滚目标验证形同虚设。"""
    from lcv.graph.builder import build_from_file
    from lcv.iterative import rollback_to_snapshot
    g = build_from_file(str(Path(__file__).resolve().parents[1] / "outputs" / "case_a_before.json"))
    h = g.hash()
    assert not rollback_to_snapshot(g, h[0], verify=False)["ok"]  # 单字符
    assert not rollback_to_snapshot(g, h[:4], verify=False)["ok"]  # 4位
    assert rollback_to_snapshot(g, h[:8], verify=False)["ok"]      # 8位正常
