"""闭环写回：语义图 diff → EDA 图元 API 调用 → 写后回读核对。

立项一句话定位要求"检测-修复-复验闭环写回"。本模块把修复后的语义图
真正落到 EDA 工程，而不是只产出 JSON 报告。

安全约束：
- 只在已激活的 PCB 文档上操作，图元 id 来自语义图（与 EDA 一一对应）；
- 写回前必须经事务护栏（调用方保证），本模块不绕过护栏；
- 写后强制回读计数，与预期不符则报告失败（不自动回滚 EDA，需调用方决策）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .graph.model import SemanticGraph, Track, Via, Pour
from .graph.builder import run_invoke, graph_from_json


@dataclass
class WriteBackReport:
    ok: bool
    op_count: int
    executed: list[dict[str, Any]]
    errors: list[dict[str, Any]]
    readback: dict[str, Any]
    expected_delta: dict[str, int]
    verified: bool

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "op_count": self.op_count,
                "executed": self.executed, "errors": self.errors,
                "readback": self.readback, "expected_delta": self.expected_delta,
                "verified": self.verified}


def _track_params(t: Track) -> dict[str, Any]:
    return {"net": t.net, "layer": t.layer, "x1": t.x1, "y1": t.y1,
            "x2": t.x2, "y2": t.y2, "width": t.width}


def _via_params(v: Via) -> dict[str, Any]:
    return {"net": v.net, "x": v.x, "y": v.y, "hole": v.drill, "diameter": v.diameter}


def diff_to_ops(before: SemanticGraph, after: SemanticGraph,
                *, include_modify: bool = True) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """计算两图之间的图元 diff，转成 write_back.js 的 ops。

    返回 (ops, expected_delta)。expected_delta 用于写后回读核对。
    """
    ops: list[dict[str, Any]] = []
    delta = {"line": 0, "via": 0, "pour": 0}

    def collect(kind: str, cls: type, params: Callable, b_items: list, a_items: list):
        b = {x.id: x for x in b_items}
        a = {x.id: x for x in a_items}
        for pid in sorted(set(b) - set(a)):
            ops.append({"op": "delete", "kind": kind, "id": pid})
            delta[kind] -= 1
        for pid in sorted(set(a) - set(b)):
            ops.append({"op": "create", "kind": kind, "params": params(a[pid])})
            delta[kind] += 1
        if include_modify:
            for pid in sorted(set(a) & set(b)):
                changes = _diff_fields(b[pid], a[pid])
                if changes:
                    ops.append({"op": "modify", "kind": kind, "id": pid, "set": changes})

    from typing import Callable
    collect("line", Track, _track_params, before.tracks, after.tracks)
    collect("via", Via, _via_params, before.vias, after.vias)
    # 覆铜 create 需复杂多边形，这里只支持 delete/modify（如实披露）
    b_pours = {p.id: p for p in before.pours}
    a_pours = {p.id: p for p in after.pours}
    for pid in sorted(set(b_pours) - set(a_pours)):
        ops.append({"op": "delete", "kind": "pour", "id": pid})
        delta["pour"] -= 1
    for pid in sorted(set(a_pours) & set(b_pours)):
        changes = _diff_fields(b_pours[pid], a_pours[pid])
        if changes:
            ops.append({"op": "modify", "kind": "pour", "id": pid, "set": changes})
    return ops, delta


_FIELD_MAP = {
    "net": "net", "layer": "layer", "x1": "startX", "y1": "startY",
    "x2": "endX", "y2": "endY", "width": "lineWidth",
    "x": "x", "y": "y", "diameter": "diameter", "drill": "hole",
}


def _diff_fields(b: Any, a: Any) -> dict[str, Any]:
    out = {}
    for py, js in _FIELD_MAP.items():
        if hasattr(a, py) and hasattr(b, py):
            bv, av = getattr(b, py), getattr(a, py)
            if bv != av and av is not None:
                out[js] = av
    return out


def check_precondition(session: str, before: SemanticGraph) -> tuple[bool, str]:
    """写前核对：EDA 当前图元计数须与 before 图一致，否则拒绝写回。

    这是防误写护栏：避免拿旧快照当 before 去删掉 EDA 里已有的新图元。
    """
    from .graph.builder import find_export_script
    try:
        script = find_export_script()
        env = run_invoke(session, script, timeout_ms=30000)
        if not env.get("ok") or not (env.get("value") or {}).get("ok"):
            return False, "无法导出 EDA 当前状态"
        cur = graph_from_json(env["value"]["graph"])
        actual = (len(cur.tracks), len(cur.vias), len(cur.pours))
        expected = (len(before.tracks), len(before.vias), len(before.pours))
        if actual != expected:
            return False, f"EDA 当前图元数 {actual} != before 图 {expected}，拒绝写回（before 快照过期）"
        return True, "precondition ok"
    except Exception as e:
        return False, f"写前核对失败: {e}"


def write_back(session: str, before: SemanticGraph, after: SemanticGraph, *,
               script: Path | None = None, verify: bool = True,
               check_pre: bool = True) -> WriteBackReport:
    """执行写回并回读核对。默认先做写前状态核对（防误写）。"""
    if check_pre:
        ok, reason = check_precondition(session, before)
        if not ok:
            return WriteBackReport(False, 0, [], [{"error": reason}], {},
                                   {"line": 0, "via": 0, "pour": 0}, False)
    ops, delta = diff_to_ops(before, after)
    if not ops:
        return WriteBackReport(True, 0, [], {}, {}, delta, True)
    from .graph.builder import find_probe_script
    script = script or find_probe_script("write_back.js")
    # 用 --args 传 JSON（避免命令行长度限制，ops 通常很小）
    import shutil, subprocess
    cmd = ["lceda-pro", "invoke", "--session", session, "--code-file", str(script),
           "--args", json.dumps({"ops": ops}, ensure_ascii=False)]
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)
    envelope = None
    for line in proc.stdout.splitlines():
        if line.strip().startswith("{"):
            try:
                envelope = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
    if envelope is None:
        raise RuntimeError(f"write_back invoke no JSON: {proc.stdout[:400]} {proc.stderr[:400]}")
    if not envelope.get("ok"):
        raise RuntimeError(f"write_back invoke failed: {envelope.get('error')}")
    v = envelope.get("value") or {}
    ok = bool(v.get("ok"))
    readback = v.get("readback") or {}
    # 回读核对：用 before 的图元数 + delta 与 EDA 回读数比对
    verified = False
    if verify:
        expected = {
            "line": len(before.tracks) + delta["line"],
            "via": len(before.vias) + delta["via"],
            "pour": len(before.pours) + delta["pour"],
        }
        verified = all(readback.get(k) == n for k, n in expected.items())
    return WriteBackReport(ok=ok and verified, op_count=len(ops),
                           executed=v.get("executed") or [], errors=v.get("errors") or [],
                           readback=readback, expected_delta=delta, verified=verified)
