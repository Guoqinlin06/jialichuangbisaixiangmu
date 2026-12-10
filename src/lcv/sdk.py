"""Python SDK：高层 API，让外部脚本/Agent 三行代码跑通闭环。

from lcv.sdk import LcvProject
p = LcvProject.load('outputs/case_a_before.json')
p.check('ddr-skew')
p.fix('ddr-skew', commit=True)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .graph.builder import build_from_file
from .graph.model import SemanticGraph
from .tx import Transaction, FixOp
from .solvers.ddr import ddr_report, extract_byte_lanes, check_skew, fix_skew
from .solvers.impedance import solve_stackup_report
from .solvers.returnpath import scan_return_path
from .solvers.si import si_report
from .solvers.pdn import pdn_report, Capacitor
from .solvers.thermal import thermal_report


class LcvProject:
    """一个工程的高层封装。"""

    def __init__(self, graph: SemanticGraph):
        self.graph = graph
        self._reports: dict[str, Any] = {}

    @classmethod
    def load(cls, path: str | Path) -> "LcvProject":
        return cls(build_from_file(Path(path)))

    def summary(self) -> dict[str, Any]:
        # 完整哈希是三形态一致性的权威依据（截断只作显示），2026-12-11 修复
        full_hash = self.graph.hash()
        sig = self.graph.netlist_signature()
        return {
            "name": self.graph.name,
            "source": self.graph.source,
            "hash": full_hash,
            "hash_short": full_hash[:16],
            "netlist_signature": sig,
            "netlist_signature_short": sig[:16],
            "metrics": self.graph.metrics(),
        }

    def check(self, kind: str, **kwargs) -> dict[str, Any]:
        if kind == "ddr-skew":
            rep = ddr_report(self.graph, threshold_ps=kwargs.get("threshold_ps", 50.0))
        elif kind == "impedance":
            rep = solve_stackup_report(self.graph)
        elif kind == "return-path":
            rep = scan_return_path(self.graph)
        elif kind == "emi":
            from .solvers.emi import emi_report
            rep = emi_report(self.graph, freq_hz=kwargs.get("freq_hz", 8.0e8),
                             current_a=kwargs.get("current_a", 0.05))
        elif kind == "si":
            rep = si_report(self.graph, kwargs.get("net", "DQ0"),
                            noise_v=kwargs.get("noise_v", 0.0),
                            coupling=kwargs.get("coupling", 0.0),
                            include_crosstalk=kwargs.get("include_crosstalk", False))
        elif kind == "pdn":
            caps = kwargs.get("caps") or self.graph.meta.get("caps", [])
            rep = pdn_report(caps)
        elif kind == "thermal":
            rep = thermal_report(self.graph, current_by_net=kwargs.get("current_by_net", {}))
        else:
            raise ValueError(f"unknown check: {kind}")
        self._reports[kind] = rep
        return rep

    def fix(self, kind: str, *, commit: bool = False, output: str | Path | None = None,
            locked: set[str] | None = None, drc: str = "geometry",
            eda_session: str | None = None) -> dict[str, Any]:
        locked = locked or set()
        if kind == "ddr-skew":
            lanes = extract_byte_lanes(self.graph)
            ops = []
            for lane in lanes:
                res = check_skew(self.graph, lane)
                if not res.violations:
                    continue
                def apply(x, _lane=lane, _res=res):
                    gf = fix_skew(x, _lane, _res)
                    x.tracks = gf.tracks
                    x.meta = gf.meta
                ops.append(FixOp(f"fix:{lane.name}", apply))
            # 用事务护栏预演（DRC 真实后端，默认几何近似并披露）
            from .drc import make_drc_backend
            tx = Transaction(self.graph, locked_ids=locked,
                             drc_check=make_drc_backend(drc, session=eda_session))
            trial, tx_report = tx.dry_run(ops, round=1)
            if not tx_report.ok:
                return {"ok": False, "guards": tx_report.to_dict()["guards"]}
            if commit:
                self.graph = trial
            return {"ok": True, "dry_run": not commit, "tx": tx_report.to_dict()}
        raise ValueError(f"fix not implemented for {kind}")

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.graph.to_json(indent=2), encoding="utf-8")
        return p
