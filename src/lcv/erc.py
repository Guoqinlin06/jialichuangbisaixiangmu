"""原理图 ERC 复验（补齐立项护栏原文"DRC-ERC 复验"的另一半）。

从 .enet 原理图网表检查电气规则：
  1. duplicate_ref       重复位号
  2. unconnected_pin     未连接引脚（按器件类型分级：电容/电阻的去耦引脚为 warning，IC 为 error）
  3. floating_net        单引脚网络（悬空网络）
  4. power_net_short     电源网成员异常（GND 与 VCC 出现在同一引脚）
  5. missing_net_ref     网络引用了不存在的位号

与 drc.py 对称：ERCResult 提供 total / violations / backend，
可直接作为 Transaction 的护栏输入（与 DRC 并列）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .manufacturing.netlist import parse_schematic_netlist


@dataclass
class ERCResult:
    backend: str
    total: int
    violations: list[dict[str, Any]]
    by_severity: dict[str, int]
    state: str = "checked"
    source: str = ""

    @property
    def ok(self) -> bool:
        return self.total == 0

    def to_dict(self) -> dict[str, Any]:
        return {"backend": self.backend, "total": self.total,
                "by_severity": self.by_severity,
                "violations": self.violations[:20], "state": self.state}


# 允许引脚悬空的无源器件前缀（去耦电容/上拉电阻等，实际设计中常见）。
# 必须"前缀紧跟数字"才算无源：旧实现 startswith 单字符前缀会把 RF1/RTC1/LED1
# 这类以 R/C/L 开头的 IC 误判为无源，使其悬空引脚降级为 warning（ERC 护栏漏报）。
_PASSIVE_REF_RE = re.compile(r"^(?:FB|TP|JP|[CRLJ])\d+$")
# 兼容旧接口（若外部引用）
_PASSIVE_PREFIXES = ("C", "R", "L", "FB", "TP", "JP", "J")


def check_erc_dict(data: dict[str, Any], *, source: str = "",
                   strict_passives: bool = False) -> ERCResult:
    """从 .enet dict 执行 ERC 检查。"""
    comps = data.get("components") or {}
    violations: list[dict[str, Any]] = []

    # 1. 重复位号
    seen: dict[str, str] = {}
    for uid, obj in comps.items():
        ref = str((obj.get("props") or {}).get("Designator", uid))
        if ref in seen:
            violations.append({"kind": "duplicate_ref", "ref": ref,
                               "uids": [seen[ref], uid], "severity": "error"})
        else:
            seen[ref] = uid

    # 2. 未连接引脚
    unconnected = []
    for uid, obj in comps.items():
        ref = str((obj.get("props") or {}).get("Designator", uid))
        passive = bool(_PASSIVE_REF_RE.match(ref))
        for pin in (obj.get("pinInfoMap") or {}).values():
            net = pin.get("net")
            if net is None or not str(net).strip():
                severity = "warning" if (passive and not strict_passives) else "error"
                unconnected.append({"kind": "unconnected_pin", "ref": ref,
                                    "pin": str(pin.get("number", "")),
                                    "severity": severity})

    # 3. 单引脚网络（悬空网络）
    net_members: dict[str, list[str]] = {}
    for uid, obj in comps.items():
        ref = str((obj.get("props") or {}).get("Designator", uid))
        for pin in (obj.get("pinInfoMap") or {}).values():
            net = pin.get("net")
            if net is not None and str(net).strip():
                net_members.setdefault(str(net), []).append(f"{ref}.{pin.get('number', '')}")
    power_nets = ("GND", "VCC", "VSS", "VDD", "VIN", "VOUT", "3V3", "5V")
    for net, members in net_members.items():
        # 电源网单点接地/单点供电是正常设计，不算悬空
        if len(members) == 1 and not any(p in net.upper() for p in power_nets):
            violations.append({"kind": "floating_net", "net": net,
                               "pin": members[0], "severity": "warning"})

    # 4. 电源网异常：同一引脚同时属于电源/地（正常不会，但脏网表可能）
    for net, members in net_members.items():
        for m in members:
            if any(p in net.upper() for p in ("VCC", "GND")):
                # 检查该引脚是否也出现在其他电源网
                for other, others in net_members.items():
                    if other != net and m in others and any(
                            p in other.upper() for p in ("VCC", "GND")):
                        violations.append({"kind": "power_net_short", "pin": m,
                                           "nets": [net, other], "severity": "error"})

    # 5. 网络引用不存在的位号（net_members 已来自 pinInfoMap，检查格式完整性）
    for net, members in net_members.items():
        for m in members:
            # m 形如 "ref.pin"；用 rsplit 只去掉末段 pin number，保留层次位号中的点
            # （如 U1.A.1 → U1.A）。旧实现 split(".")[0] 会把层次位号截成 U1，
            # 导致合法设计被误报 missing_net_ref（2026-12-12 修正）。
            ref = m.rsplit(".", 1)[0]
            if ref not in seen:
                violations.append({"kind": "missing_net_ref", "net": net,
                                   "ref": ref, "severity": "error"})

    violations.extend(unconnected)
    by_sev = {}
    for v in violations:
        by_sev[v["severity"]] = by_sev.get(v["severity"], 0) + 1
    return ERCResult(backend="enet-schematic", total=len(violations),
                     violations=violations, by_severity=by_sev, source=source)


def check_erc(path: str | Path, **kwargs) -> ERCResult:
    """从 .enet 文件执行 ERC。"""
    import json
    p = Path(path)
    return check_erc_dict(json.loads(p.read_text(encoding="utf-8")),
                          source=str(p), **kwargs)


def erc_from_semantic_graph(graph) -> ERCResult:
    """从语义图（无原理图信息）执行简化 ERC——如实标注后端与局限。"""
    violations = []
    for net in graph.net_names():
        pins = [t for t in graph.tracks if t.net == net]
        if not pins and not any(v.net == net for v in graph.vias):
            violations.append({"kind": "floating_net", "net": net,
                               "severity": "warning"})
    return ERCResult(backend="semantic-graph-simplified", total=len(violations),
                     violations=violations,
                     by_severity={"warning": len(violations)},
                     state="simplified_no_schematic")
