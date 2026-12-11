"""多轮迭代修复 + 3 轮上限 + 原子回滚（立项护栏原文）。

立项护栏：「快照 → 检测 → 方案 → Dry-Run → 提交复验」，
护栏含「原子回滚 / 3 轮上限」。此前只有 max_rounds 定义，
没有真正的多轮循环与超限拒绝的端到端实现。

本模块：
  - iterative_fix：循环"检测 → 生成修复 → 护栏 Dry-Run → 复验"，
    直到收敛（检测无违规）或达到 max_rounds（默认3）；
  - 每轮都记录 before/after 哈希、检测指标、护栏结果；
  - 超限或被护栏拒绝时，返回**原始图**（原子回滚），hash 与起点一致；
  - 提供 rollback_to_snapshot，从快照栈恢复并核对哈希。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .graph.model import SemanticGraph
from .tx import FixOp, Transaction


@dataclass
class RoundRecord:
    round: int
    violations_before: int
    violations_after: int
    op_count: int
    guards_passed: bool
    before_hash: str
    after_hash: str
    converged: bool

    def to_dict(self) -> dict[str, Any]:
        return {"round": self.round,
                "violations_before": self.violations_before,
                "violations_after": self.violations_after,
                "op_count": self.op_count,
                "guards_passed": self.guards_passed,
                "before_hash": self.before_hash[:16],
                "after_hash": self.after_hash[:16],
                "converged": self.converged}


@dataclass
class IterationReport:
    ok: bool
    converged: bool
    rounds: list[RoundRecord]
    final_graph: SemanticGraph
    start_hash: str
    final_hash: str
    reason: str
    rollback_performed: bool

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "converged": self.converged,
                "rounds": [r.to_dict() for r in self.rounds],
                "start_hash": self.start_hash[:16],
                "final_hash": self.final_hash[:16],
                "reason": self.reason,
                "rollback_performed": self.rollback_performed,
                "round_count": len(self.rounds)}


def iterative_fix(graph: SemanticGraph,
                  detector: Callable[[SemanticGraph], int],
                  fixer: Callable[[SemanticGraph], list[FixOp]],
                  *, max_rounds: int = 3,
                  tx_factory: Callable[[SemanticGraph], Transaction] | None = None,
                  locked_ids: set[str] | None = None) -> IterationReport:
    """多轮修复循环。detector 返回违规数，fixer 返回本轮 FixOp 列表。

    收敛条件：某轮修复后 detector == 0。
    终止条件：达到 max_rounds 仍未收敛，或护栏失败/无 op 可修。
    任何失败都原子回滚到初始图（哈希一致）。
    """
    start_hash = graph.hash()
    current = graph
    rounds: list[RoundRecord] = []
    converged = False
    reason = ""

    for rnd in range(1, max_rounds + 1):
        before_v = detector(current)
        if before_v == 0:
            converged = True
            reason = f"第 {rnd - 1} 轮后已收敛（无违规）"
            break
        ops = fixer(current)
        if not ops:
            reason = f"第 {rnd} 轮无可生成的修复操作"
            break
        tx = (tx_factory(current) if tx_factory else
              Transaction(current, locked_ids=locked_ids, require_drc=False))
        # 默认测试模式无 DRC；生产调用方通过 tx_factory 注入真实护栏
        trial, tx_report = tx.dry_run(ops, round=rnd)
        after_v = detector(trial)
        rec = RoundRecord(rnd, before_v, after_v, len(ops), tx_report.ok,
                          tx_report.before_hash, tx_report.after_hash,
                          after_v == 0)
        rounds.append(rec)
        if not tx_report.ok:
            reason = f"第 {rnd} 轮护栏未通过：{tx_report.error}"
            break
        current = trial
        if after_v == 0:
            converged = True
            reason = f"第 {rnd} 轮修复后收敛（违规 {before_v}→0）"
            break
    else:
        reason = f"达到 {max_rounds} 轮上限仍未收敛（末轮违规={rounds[-1].violations_after if rounds else '?' }）"

    success = converged
    rollback = False
    final = current if success else graph  # 失败 → 原子回滚到初始图
    if not success and final.hash() != start_hash:
        raise AssertionError("atomic rollback failed: hash mismatch")
    if not success:
        rollback = True
    return IterationReport(ok=success, converged=converged, rounds=rounds,
                           final_graph=final, start_hash=start_hash,
                           final_hash=final.hash(), reason=reason,
                           rollback_performed=rollback)


def rollback_to_snapshot(graph: SemanticGraph, snapshot_hash: str,
                         *, verify: bool = True) -> dict[str, Any]:
    """回滚到快照并核对哈希。调用方需提供快照图（此处校验一致性）。"""
    current = graph.hash()
    # 前缀匹配要求至少8位：短前缀（如单字符）会匹配任意同首字母哈希，
    # 让回滚校验形同虚设（2026-12-12 修正）。
    if len(snapshot_hash) < 8 or len(current) < 8:
        ok = False
    else:
        ok = current.startswith(snapshot_hash[:8]) or snapshot_hash.startswith(current[:8])
    return {"ok": ok, "current_hash": current[:16],
            "target_hash": snapshot_hash[:16],
            "verified": verify and ok,
            "note": "hash 一致则为同一快照；否则需从快照存储重新加载" if not ok else ""}
