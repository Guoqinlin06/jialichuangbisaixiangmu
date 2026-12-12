"""MCP Server（验收项 8.1）：七工具，JSON-RPC over stdio，纯标准库实现。

MCP 是"供外部 Agent 调用的受控接口"——工具自身不调用大模型。
七工具（对齐立项方案）：
  graph_summary  图摘要（默认返回摘要级上下文）
  graph_slice    按网络/层/区域切片（切片级）
  run_check      运行检查（摘要/明细可选）
  plan_fix       生成修复计划（dry-run，不写）
  commit_fix     提交修复（需护栏全通过）
  rollback       回滚到快照
  lock_objects   锁定对象（护栏1）

三级上下文返回：摘要（默认）→ 切片 → 明细（分页 + 提示剩余条数），
避免大图把 Agent 上下文撑爆。

协议：stdin 逐行 JSON-RPC 2.0，stdout 逐行响应。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

from .graph.model import SemanticGraph
from .graph.builder import build_from_file
from .tx import Transaction, FixOp
from .solvers.ddr import ddr_report, extract_byte_lanes, check_skew, fix_skew
from .solvers.returnpath import scan_return_path

DEFAULT_GRAPH = "outputs/case_a_before.json"

TOOLS: dict[str, dict[str, Any]] = {
    "graph_summary": {"description": "返回语义图摘要（器件/网络/走线/过孔/覆铜计数 + 哈希）", "input": {"graph": "path", "level": "summary|slice|detail"}},
    "graph_slice": {"description": "按网络/层/区域切片返回图元明细（分页）", "input": {"graph": "path", "by": "net|layer|region", "value": "value", "offset": 0, "limit": 20}},
    "run_check": {"description": "运行检查：ddr-skew / return-path / impedance / diff-pair", "input": {"graph": "path", "kind": "ddr-skew", "level": "summary|detail"}},
    "plan_fix": {"description": "生成修复计划（Dry-Run + 护栏预演，不写盘）。当前支持 kind=ddr-skew；return-path/impedance 为检测/规划类，无自动修复器（立项范围）", "input": {"graph": "path", "kind": "ddr-skew"}, "enums": {"kind": ["ddr-skew"]}},
    "commit_fix": {"description": "提交修复（护栏全通过才产出新图）。当前仅 ddr-skew 有自动修复器；return-path/impedance 为检测/规划类", "input": {"graph": "path", "kind": "ddr-skew", "output": "path"}, "enums": {"kind": ["ddr-skew"]}},
    "rollback": {"description": "回滚到指定快照哈希", "input": {"graph": "path", "to": "hash"}},
    "lock_objects": {"description": "登记锁定对象 id（护栏1：修复前后哈希不变）", "input": {"graph": "path", "ids": ["id"]}},
}


def _input_schema(example: dict[str, Any], enums: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """把 TOOLS 的示例值转成标准 JSON Schema（MCP 客户端要求 properties 为 schema 对象）。

    示例约定：字符串含 '|' → enum；'path'/'hash'/'value' → string+description；
    数字 → integer/number；list → array。
    """
    props: dict[str, Any] = {}
    enums = enums or {}
    for name, sample in example.items():
        if name in enums:
            props[name] = {"type": "string", "enum": list(enums[name])}
            continue
        if isinstance(sample, bool):
            props[name] = {"type": "boolean"}
        elif isinstance(sample, int):
            props[name] = {"type": "integer", "default": sample}
        elif isinstance(sample, float):
            props[name] = {"type": "number", "default": sample}
        elif isinstance(sample, list):
            item_type = "string"
            if sample and isinstance(sample[0], int):
                item_type = "integer"
            props[name] = {"type": "array", "items": {"type": item_type}}
        elif isinstance(sample, str) and "|" in sample:
            props[name] = {"type": "string", "enum": sample.split("|")}
        elif isinstance(sample, str):
            props[name] = {"type": "string", "description": sample}
        else:
            props[name] = {}
    return {"type": "object", "properties": props,
            "required": [k for k, v in example.items()
                         if isinstance(v, str) and v in ("path", "hash")]}


class MCPContext:
    """会话状态：当前图、锁定对象、快照栈。"""

    def __init__(self):
        self.graph: SemanticGraph | None = None
        self.graph_path: str = ""
        self.locked: set[str] = set()
        self.snapshots: list[str] = []

    def load(self, path: str) -> SemanticGraph:
        self.graph = build_from_file(Path(path))
        self.graph_path = path
        self.snapshots.append(self.graph.hash())
        return self.graph

    def ensure(self) -> SemanticGraph:
        if self.graph is None:
            self.load(DEFAULT_GRAPH)
        assert self.graph is not None
        return self.graph


CTX = MCPContext()


def _page(items: list[Any], offset: int, limit: int) -> dict[str, Any]:
    """分页：钳制负 offset/limit，保证 len(items)+offset+remaining==total 不变量。

    负 offset 曾让 Python 切片 items[-2:1] 返回空但 remaining 算出 12>total；
    负 limit 曾让 items[0:-1] 返回几乎全部。两者都属分页语义错乱，此处钳制为 0。
    """
    total = len(items)
    offset = max(0, int(offset))
    limit = max(0, int(limit))
    chunk = items[offset:offset + limit]
    used = offset + len(chunk)
    return {
        "items": chunk,
        "total": total, "offset": offset, "limit": limit,
        "remaining": max(0, total - used),
        "hint": "more pages available" if used < total else "end of list",
    }


def tool_graph_summary(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    level = args.get("level", "summary")
    # 完整哈希保证 CLI/SDK/MCP 三形态一致（截断值另给 short 字段），2026-12-11 修复
    full_hash, sig = g.hash(), g.netlist_signature()
    base = {
        "name": g.name, "hash": full_hash, "hash_short": full_hash[:16],
        "netlist_signature": sig, "netlist_signature_short": sig[:16],
        "metrics": g.metrics(),
    }
    if level == "detail":
        base["nets"] = g.net_names()
    return base


def tool_graph_slice(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    by, value = args.get("by", "net"), args.get("value", "")
    offset, limit = int(args.get("offset", 0)), int(args.get("limit", 20))
    if by == "net":
        nets = value.split(",") if isinstance(value, str) else value
        s = g.slice_by_net(nets)
        items = [{"id": t.id, "net": t.net, "layer": t.layer} for t in s.tracks]
    elif by == "layer":
        layers = [int(x) for x in (value.split(",") if isinstance(value, str) else value)]
        s = g.slice_by_layer(layers)
        items = [{"id": t.id, "layer": t.layer, "net": t.net} for t in s.tracks]
    elif by == "region":
        coords = [float(x) for x in value.split(",")] if isinstance(value, str) else value
        s = g.slice_by_region(*coords)
        items = [{"id": t.id, "net": t.net} for t in s.tracks]
    else:
        raise ValueError(f"unknown slice by: {by}")
    return {"by": by, "value": value, "page": _page(items, offset, limit)}


def tool_run_check(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    kind = args.get("kind", "ddr-skew")
    level = args.get("level", "summary")
    if kind == "ddr-skew":
        rep = ddr_report(g)
        if level == "summary":
            return {"kind": kind, "summary": rep["summary"]}
        return {"kind": kind, "report": rep}
    if kind == "return-path":
        rep = scan_return_path(g)
        return {"kind": kind, "summary": rep["summary"]} if level == "summary" else {"kind": kind, "report": rep}
    if kind == "diff-pair":
        from .solvers.diffpair import diff_pair_report
        rep = diff_pair_report(g, args.get("pos_net", "USB_DP"), args.get("neg_net", "USB_DN"))
        return {"kind": kind, "summary": {"verdict": rep["verdict"], "skew_mm": rep["skew_mm"],
                "min_spacing_mm": rep["min_spacing_mm"], "failed_items": rep["failed_items"]},
                } if level == "summary" else {"kind": kind, "report": rep}
    if kind == "impedance":
        from .solvers.impedance import solve_stackup_report
        rep = solve_stackup_report(g)
        return {"kind": kind, "summary": rep["deviation_summary"]}
    raise ValueError(f"unknown check: {kind}")


def _ddr_ops(g: SemanticGraph) -> list[FixOp]:
    ops = []
    for lane in extract_byte_lanes(g):
        res = check_skew(g, lane)
        if not res.violations:
            continue
        def apply(x, _lane=lane, _res=res):
            gf = fix_skew(x, _lane, _res)
            x.tracks = gf.tracks
            x.meta = gf.meta
        ops.append(FixOp(f"fix:{lane.name}", apply))
    return ops


def tool_plan_fix(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    kind = args.get("kind", "ddr-skew")
    if kind != "ddr-skew":
        raise ValueError(f"plan_fix not implemented for {kind}")
    ops = _ddr_ops(g)
    from .drc import make_drc_backend
    tx = Transaction(g, locked_ids=CTX.locked,
                     drc_check=make_drc_backend("geometry"))
    trial, rep = tx.dry_run(ops, round=1)
    return {"kind": kind, "op_count": len(ops), "guards": rep.to_dict()["guards"], "ok": rep.ok,
            "before_hash": rep.before_hash, "after_hash": rep.after_hash}


def tool_commit_fix(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    kind = args.get("kind", "ddr-skew")
    if kind != "ddr-skew":
        raise ValueError(f"commit_fix not implemented for {kind}")
    ops = _ddr_ops(g)
    from .drc import make_drc_backend
    tx = Transaction(g, locked_ids=CTX.locked,
                     drc_check=make_drc_backend("geometry"))
    trial, rep = tx.dry_run(ops, round=1)
    if not rep.ok:
        return {"ok": False, "reason": "guards failed", "guards": rep.to_dict()["guards"]}
    CTX.graph = trial
    output = args.get("output")
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(trial.to_json(indent=2), encoding="utf-8")
    return {"ok": True, "hash": trial.hash()[:16], "output": output,
            "guards": rep.to_dict()["guards"]}


def tool_rollback(args: dict[str, Any]) -> dict[str, Any]:
    g = CTX.ensure()
    to = args.get("to", "")
    cur = g.hash()
    # 前缀匹配要求至少8位（与快照哈希前8位等长）：短前缀如 "f" 会匹配任意
    # 同首字母哈希，等于不验证目标就回滚（2026-12-12 修正）。
    if to and (len(to) < 8 or not cur.startswith(to[:8])):
        return {"ok": False, "reason": "hash mismatch or prefix too short", "current": cur[:16]}
    if CTX.graph_path:
        CTX.load(CTX.graph_path)  # 从原始来源重建 = 回滚
    return {"ok": True, "restored": CTX.graph.hash()[:16]}


def tool_lock_objects(args: dict[str, Any]) -> dict[str, Any]:
    ids = args.get("ids", [])
    CTX.locked.update(str(x) for x in ids)
    return {"ok": True, "locked_count": len(CTX.locked), "ids": sorted(CTX.locked)}


TOOL_IMPL: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "graph_summary": tool_graph_summary,
    "graph_slice": tool_graph_slice,
    "run_check": tool_run_check,
    "plan_fix": tool_plan_fix,
    "commit_fix": tool_commit_fix,
    "rollback": tool_rollback,
    "lock_objects": tool_lock_objects,
}


def handle(msg: dict[str, Any]) -> dict[str, Any]:
    """处理一条 JSON-RPC 消息。"""
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid,
                "result": {"protocolVersion": "2024-11-05", "serverInfo": {"name": "lcv", "version": "0.4.0"},
                           "capabilities": {"tools": {}}}}
    if method == "tools/list":
        tools = [{"name": n, "description": v["description"],
                  "inputSchema": _input_schema(v["input"], v.get("enums"))}
                 for n, v in TOOLS.items()]
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": tools}}
    if method == "tools/call":
        params = msg.get("params", {})
        name, arguments = params.get("name", ""), params.get("arguments", {})
        if name not in TOOL_IMPL:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown tool: {name}"}}
        try:
            # 允许在参数中切换工程
            if "graph" in arguments and arguments["graph"] and arguments["graph"] != CTX.graph_path:
                CTX.load(arguments["graph"])
            result = TOOL_IMPL[name](arguments)
            return {"jsonrpc": "2.0", "id": mid,
                    "result": {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32000, "message": str(e)}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method: {method}"}}


def serve() -> None:
    """MCP stdio 服务主循环。"""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle(msg)
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def build_agent_manifest() -> dict[str, Any]:
    """导出供外部大模型 Agent 调用的工具清单与接入说明。

    国内主流大模型（DeepSeek/通义/Kimi/智谱/豆包/文心/混元等）大多支持
    function calling / MCP。本清单给出与 tools/list 一致的标准工具定义，
    Agent 侧按各家格式包装即可调用；lcv 工具自身仍不调用大模型、不上传数据。
    """
    tools = [{"name": n, "description": v["description"],
              "inputSchema": _input_schema(v["input"], v.get("enums"))}
             for n, v in TOOLS.items()]
    return {
        "protocol": "mcp-1.0",
        "transport": "stdio",
        "server_command": "lcv mcp serve",
        "description": "lcv 版图验证与修复工具链 · 供外部大模型 Agent 调用的受控接口",
        "tools": tools,
        "function_calling_example": {
            "note": "各家 function calling 格式不同，将下列 tool 定义按其要求包装；"
                    "参数用 inputSchema 的 properties 构造。",
            "tool": tools[0],
        },
        "safety": {
            "dry_run_first": "修复类先 plan_fix（Dry-Run+护栏），确认后 commit_fix",
            "lock_objects": "用 lock_objects 锁定关键图元，护栏保证其哈希不变",
            "no_auto_model_call": "工具自身不调用大模型、不上传工程数据",
        },
        "domestic_llm_providers": [
            "DeepSeek", "通义千问", "Kimi", "智谱GLM", "豆包", "文心一言",
            "腾讯混元", "MiniMax", "硅基流动", "本地Ollama",
        ],
        "other_llm_providers": ["OpenAI（ChatGPT/GPT 全系列）"],
        "model_discovery": "lcv ai models --live --provider <厂商> 经 GET /models 实时拉取该账号全部模型；"
                           "--model 接受任意模型 ID 直通，不硬编码白名单",
    }


if __name__ == "__main__":
    serve()
