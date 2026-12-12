"""Python SDK：高层 API，让外部脚本/Agent 三行代码跑通闭环。

from lcv.sdk import LcvProject
p = LcvProject.load('outputs/case_a_before.json')
p.check('ddr-skew')
p.fix('ddr-skew', commit=True)

可选 AI（需配置 API Key，与 CLI/MCP 对齐）：
p.explain_ai('ddr-skew')     # 解读已 check 的报告
p.suggest_ai('ddr-skew')     # 修复建议
p.ask_ai('跨分割回流怎么查？', history=[('前问', '前答')])  # 多轮问答
云端 provider 会上传所选报告，本地 Ollama 不上传；无 key 抛 LLMError(config)。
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
from .solvers.diffpair import diff_pair_report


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
        elif kind == "diff-pair":
            rep = diff_pair_report(
                self.graph,
                kwargs.get("pos_net", "USB_DP"),
                kwargs.get("neg_net", "USB_DN"),
                skew_max_mm=kwargs.get("skew_max_mm", 0.254),
                spacing_min_mm=kwargs.get("spacing_min_mm", 0.1524),
                max_vias=kwargs.get("max_vias", 2),
            )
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

    # ---- 可选 AI 能力（需配置 API Key；与 CLI/MCP 对齐）----
    # 数据披露：explain_ai/suggest_ai 会把所选报告内容发往你配置的模型端点。
    # 本地 Ollama 不上传；云端 provider 会上传。无 key 时抛 LLMError(kind=config)。

    def _report_for_ai(self, kind: str | None) -> tuple[dict[str, Any], str]:
        """取一份已 check() 的报告；kind=None 时取全部已缓存报告的合并视图。"""
        if not self._reports:
            raise ValueError("尚无检查报告，请先调用 check(kind)")
        if kind is not None:
            if kind not in self._reports:
                raise ValueError(f"报告 {kind} 不存在，请先 check('{kind}')")
            return self._reports[kind], kind
        if len(self._reports) == 1:
            k = next(iter(self._reports))
            return self._reports[k], k
        return {"cases": dict(self._reports)}, "all-checks"

    def explain_ai(self, kind: str | None = None, config: Any = None) -> Any:
        """用大模型解读一份 check() 报告（kind=None=全部）。返回 llm.LLMResult。"""
        from .ai import explain_report
        report, label = self._report_for_ai(kind)
        return explain_report(report, label, config)

    def suggest_ai(self, kind: str | None = None, config: Any = None) -> Any:
        """用大模型给出修复建议（kind=None=全部）。返回 llm.LLMResult。"""
        from .ai import suggest_report
        report, label = self._report_for_ai(kind)
        return suggest_report(report, label, config)

    def ask_ai(self, question: str, config: Any = None,
               history: list[tuple[str, str]] | None = None) -> Any:
        """关于 lcv 的多轮自然语言问答。history=[(问,答),...] 用于追问。"""
        from .ai import ask
        return ask(question, config, history=history)
