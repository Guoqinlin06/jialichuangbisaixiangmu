"""事务护栏：快照 / 网表等价 / DRC 复验 / 原子回滚 / 3 轮上限。

五道护栏（对齐立项方案）：
1. 锁定对象哈希不变（LOCKED 图元修复前后必须一致）
2. 网表等价核验（netlist_signature 不变）
3. DRC/ERC 复验（修复后 check 必须提升或至少不劣化）
4. 失败原子回滚（任一护栏失败 → 整批变更不落地）
5. 最多 3 轮迭代（防止无限修复循环）

设计：变更以 FixOp 描述，事务在深拷贝的语义图上预演（dry-run），
全部护栏通过后才产出 commit 用的新图；调用方再把新图写回 EDA。
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .graph.model import SemanticGraph

MAX_ROUNDS = 3


@dataclass
class GuardResult:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class FixOp:
    """单个修复操作：在语义图上原地修改，由具体求解器产出。"""
    name: str
    apply: Callable[[SemanticGraph], None] = field(repr=False)
    # 受影响图元 id（用于锁定对象核验时排除）
    affected_ids: list[str] = field(default_factory=list)


@dataclass
class Snapshot:
    """快照：语义图深拷贝 + 哈希 + 轮次。"""
    graph: SemanticGraph
    graph_hash: str
    netlist_sig: str
    round: int = 0

    @classmethod
    def capture(cls, graph: SemanticGraph, round: int = 0) -> "Snapshot":
        return cls(copy.deepcopy(graph), graph.hash(), graph.netlist_signature(), round)


@dataclass
class TxReport:
    """事务报告：可序列化为 JSON。"""
    ok: bool
    round: int
    guards: list[GuardResult]
    before_hash: str
    after_hash: str
    before_metrics: dict[str, Any]
    after_metrics: dict[str, Any]
    ops: list[str]
    rollback_to: Optional[str] = None
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok, "round": self.round,
            "guards": [{"name": g.name, "passed": g.passed, "detail": g.detail} for g in self.guards],
            "before_hash": self.before_hash, "after_hash": self.after_hash,
            "before_metrics": self.before_metrics, "after_metrics": self.after_metrics,
            "ops": self.ops, "rollback_to": self.rollback_to, "error": self.error,
        }


class Transaction:
    """一次修复事务：在副本上预演，护栏全通过才产出可提交的新图。"""

    def __init__(self, graph: SemanticGraph, *, max_rounds: int = MAX_ROUNDS,
                 locked_ids: Optional[set[str]] = None,
                 drc_check: Optional[Callable[[SemanticGraph], Any]] = None,
                 require_drc: bool = True,
                 erc_check: Optional[Callable[[], Any]] = None):
        """require_drc=True（默认，严格模式）：没有真实 DRC 钩子则护栏失败。
        erc_check 可选：原理图 ERC（静态），修复前后 error 数不得增加。
        """
        self.original = graph
        self.max_rounds = max_rounds
        self.locked_ids = set(locked_ids or set())
        self.drc_check = drc_check
        self.require_drc = require_drc
        self.drc_backend: str = "none"
        self.erc_check = erc_check
        self._locks_before = self._snapshot_locks(graph)

    def _snapshot_locks(self, g: SemanticGraph) -> dict[str, str]:
        import hashlib
        out: dict[str, str] = {}
        for item in list(g.tracks) + list(g.vias) + list(g.pours):
            if item.id in self.locked_ids:
                out[item.id] = hashlib.sha256(repr(copy.deepcopy(item)).encode()).hexdigest()
        return out

    def _check_locks(self, g: SemanticGraph) -> GuardResult:
        # fail-closed：声明了锁定 id 却一个都没在图里找到（拼错/指向已删对象），
        # 不能显示"全部不变"假装保护成功——那是空的假护栏。
        if self.locked_ids and not self._locks_before:
            missing = sorted(self.locked_ids)
            return GuardResult("locked_hash", False,
                               f"锁定对象未找到: {missing}（锁定 id 拼错或图元不存在，护栏拒绝放行）")
        after = self._snapshot_locks(g)
        diffs = [k for k, v in self._locks_before.items() if after.get(k) != v]
        return GuardResult("locked_hash", not diffs,
                           f"锁定对象数={len(self._locks_before)}, 变更={diffs}" if diffs else
                           f"锁定对象数={len(self._locks_before)}, 全部不变")

    def _check_netlist(self, before: SemanticGraph, after: SemanticGraph) -> GuardResult:
        b, a = before.netlist_signature(), after.netlist_signature()
        return GuardResult("netlist_equiv", b == a,
                           f"before={b[:12]}, after={a[:12]}" if b != a else "网表签名一致")

    @staticmethod
    def _drc_count(r: Any) -> int:
        """从 DRC 后端结果提取违规总数。

        fail-closed：无法识别的返回类型必须抛错（由 _check_drc 捕获 → 护栏失败），
        绝不静默当作 0 违规——否则后端格式变更/异常返回会让护栏假通过，
        变成"看似有护栏、实际没检查"的假安全。
        """
        if hasattr(r, "total"):
            return int(r.total)
        if isinstance(r, dict):
            if "total" in r:
                return int(r["total"])
            if "violations" in r:
                v = r["violations"]
                return len(v) if isinstance(v, list) else int(bool(v))
        raise ValueError(f"无法识别的 DRC 结果格式: {type(r).__name__}，护栏拒绝放行")

    def _check_drc(self, before: SemanticGraph, after: SemanticGraph) -> GuardResult:
        if self.drc_check is None:
            if self.require_drc:
                return GuardResult("drc_recheck", False,
                                   "严格模式：未提供 DRC 后端，护栏不通过（须显式 drc_check 或 require_drc=False）")
            return GuardResult("drc_recheck", True, "DRC 护栏已显式跳过（非严格模式，仅测试用）")
        try:
            b = self.drc_check(before)
            a = self.drc_check(after)
            # 记录后端名，供报告披露近似性
            self.drc_backend = str(getattr(a, "backend", "custom"))
            bt, at = self._drc_count(b), self._drc_count(a)
            return GuardResult("drc_recheck", at <= bt,
                               f"backend={self.drc_backend}, 修复前违规={bt}, 修复后违规={at}")
        except Exception as e:  # DRC 钩子失败 → 护栏失败，禁止提交
            return GuardResult("drc_recheck", False, f"DRC 复验异常: {e}")

    def _check_erc(self) -> GuardResult | None:
        """ERC 静态复验：原理图侧错误数不得因修复增加。未提供则跳过（不假装检查）。"""
        if self.erc_check is None:
            return None
        try:
            r = self.erc_check()
            # fail-closed：返回值必须是可识别的 ERC 结果（有 by_severity 或 violations），
            # 否则 getattr 的默认值 0 会让护栏假通过（与 DRC 护栏同类漏洞）。
            has_structure = hasattr(r, "by_severity") or (
                isinstance(r, dict) and ("by_severity" in r or "violations" in r))
            if not has_structure:
                raise ValueError(f"无法识别的 ERC 结果格式: {type(r).__name__}，护栏拒绝放行")
            if isinstance(r, dict):
                sev = r.get("by_severity") or {}
                errs = int(sev.get("error", 0))
                total = int(r.get("total", 0))
                backend = str(r.get("backend", "custom"))
            else:
                errs = int((getattr(r, "by_severity", {}) or {}).get("error", 0))
                total = int(getattr(r, "total", 0))
                backend = str(getattr(r, "backend", "custom"))
            if errs > 0:
                return GuardResult("erc_recheck", False,
                                   f"backend={backend}, ERC error={errs}, total={total}（须先修原理图）")
            return GuardResult("erc_recheck", True,
                               f"backend={backend}, ERC error=0, total={total}")
        except Exception as e:
            return GuardResult("erc_recheck", False, f"ERC 复验异常: {e}")

    def dry_run(self, ops: list[FixOp], round: int = 1) -> tuple[SemanticGraph, TxReport]:
        """在深拷贝上预演修复，返回 (新图, 事务报告)。不修改原图。"""
        if round > self.max_rounds:
            raise ValueError(f"迭代轮次 {round} 超过上限 {self.max_rounds}")
        before = self.original
        trial = copy.deepcopy(before)
        before_hash, after_hash = before.hash(), trial.hash()
        for op in ops:
            op.apply(trial)
        after_hash = trial.hash()

        guards = [
            self._check_locks(trial),
            self._check_netlist(before, trial),
            self._check_drc(before, trial),
        ]
        erc_guard = self._check_erc()
        if erc_guard is not None:
            guards.append(erc_guard)
        ok = all(g.passed for g in guards)
        report = TxReport(
            ok=ok, round=round, guards=guards,
            before_hash=before_hash, after_hash=after_hash,
            before_metrics=before.metrics(), after_metrics=trial.metrics(),
            ops=[op.name for op in ops],
            rollback_to=before_hash if not ok else None,
            error="" if ok else "护栏未通过，变更未落地",
        )
        return (trial if ok else copy.deepcopy(before)), report

    def commit(self, graph: SemanticGraph) -> SemanticGraph:
        """提交事务：返回新图（调用方负责写回 EDA）。"""
        return graph
