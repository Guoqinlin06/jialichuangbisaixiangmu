"""ECO 一键写回闭环（立项"检测-修复-复验-写回"的串联）。

把此前分散的四步串成一条链：
  1. eco_local_reroute 局部重布（锁定对象不动）
  2. Transaction 护栏（锁定哈希 / 网表等价 / DRC / ERC）
  3. DualChannelGate 双通道门禁（超阈值拒绝写回）
  4. write_back 写回 EDA + 回读核对

任一步失败都停在原地，不写回 EDA（原子性）。
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .graph.model import SemanticGraph
from .solvers.eco import eco_local_reroute
from .tx import Transaction, FixOp


@dataclass
class EcoFlowReport:
    ok: bool
    stage: str
    reason: str
    eco: dict[str, Any]
    guards: list[dict[str, Any]]
    gate: dict[str, Any] | None
    writeback: dict[str, Any] | None

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "stage": self.stage, "reason": self.reason,
                "eco": {k: v for k, v in self.eco.items() if k != "graph"},
                "guards": self.guards, "gate": self.gate, "writeback": self.writeback}


def eco_write_back(before: SemanticGraph, net: str, *,
                   locked_ids: set[str] | None = None,
                   new_path: list[tuple[float, float]] | None = None,
                   session: str | None = None,
                   alt_graph: SemanticGraph | None = None,
                   drc_check=None, erc_check=None) -> EcoFlowReport:
    """执行 ECO 全链路。session 为空则只到门禁，不实际写回（dry-run）。"""
    locked_ids = locked_ids or set()
    # 1. ECO 局部重布
    ec = eco_local_reroute(before, net, locked_ids=locked_ids, new_path=new_path)
    after = ec["graph"]

    # 2. 事务护栏：把 ECO 变化包装成 FixOp（直接替换 tracks）
    def apply_eco(x: SemanticGraph) -> None:
        x.tracks = copy.deepcopy(after.tracks)
    tx = Transaction(before, locked_ids=locked_ids,
                     drc_check=drc_check, erc_check=erc_check,
                     require_drc=drc_check is not None)
    trial, txr = tx.dry_run([FixOp(f"eco:{net}", apply_eco)], round=1)
    guards = [{"name": g.name, "passed": g.passed, "detail": g.detail} for g in txr.guards]
    if not txr.ok:
        return EcoFlowReport(False, "guards", txr.error, ec, guards, None, None)

    # 3. 双通道门禁
    from .dual_channel import gate_for_write_back
    gate = gate_for_write_back(before, trial, alt_graph)
    if not gate.allow_write_back:
        return EcoFlowReport(False, "gate", gate.reason, ec, guards,
                             gate.to_dict(), None)

    # 4. 写回（仅在提供 session 时）
    if not session:
        return EcoFlowReport(True, "gate", "门禁通过；未提供 session，未实际写回（dry-run）",
                             ec, guards, gate.to_dict(), None)
    from .writeback import write_back
    rep = write_back(session, before, trial)
    if not rep.ok:
        return EcoFlowReport(False, "writeback", "写回或回读核对失败", ec, guards,
                             gate.to_dict(), rep.to_dict())
    return EcoFlowReport(True, "writeback", "ECO 已写回并回读核对", ec, guards,
                         gate.to_dict(), rep.to_dict())
