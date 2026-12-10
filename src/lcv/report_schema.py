"""验收报告 Schema 契约（阶段5第9轮）。

所有 lcv 生成的 JSON 报告都应有稳定的字段与类型，下游（README/评审/脚本）
不再靠猜。本模块定义核心报告的必需字段契约并提供校验函数。

不强制额外字段——只约束"必须存在且类型正确"，方便后续演进。
"""

from __future__ import annotations

from typing import Any

# 每种报告的必需字段 → 期望类型
SCHEMAS: dict[str, dict[str, type | tuple[type, ...]]] = {
    "ddr": {"lanes": list, "summary": dict},
    "emi": {"radiator_count": int, "radiators": list, "assumptions": dict},
    "erc": {"backend": str, "total": int, "by_severity": dict},
    "verify": {"interception": dict, "rebuild_stats": dict, "clearance": dict},
    "dual_check": {"cross_check_passed": bool, "gate": dict, "channel_a": dict},
    "plan": {"target_ohm": (int, float), "candidates": list, "recommended": (dict, type(None))},
    "offline": {"channel": dict, "metrics": dict},
    "advanced": {"cases": dict},
}

# 通用数值单位约定（报告里出现这些字段名时，单位固定）
UNIT_CONVENTIONS = {
    "*_mil": "mil",
    "*_ps": "picosecond",
    "*_db": "dB",
    "*_dbuv_m": "dBµV/m",
    "*_pct": "percent (0-100)",
    "*_mm2": "square millimeter",
    "*_ohm": "ohm",
}


def validate(schema_name: str, report: dict[str, Any]) -> tuple[bool, list[str]]:
    """校验报告符合契约，返回 (是否通过, 错误列表)。"""
    schema = SCHEMAS.get(schema_name)
    if schema is None:
        return False, [f"unknown schema: {schema_name}"]
    errors = []
    for field, expected in schema.items():
        if field not in report:
            errors.append(f"missing field: {field}")
            continue
        if not isinstance(report[field], expected):
            errors.append(f"{field}: expected {expected}, got {type(report[field]).__name__}")
    # pct 字段值域检查（0-100）
    for k, v in _flatten(report).items():
        if k.endswith("_pct") and isinstance(v, (int, float)) and not (0 <= v <= 100):
            errors.append(f"{k}={v} out of percent range [0,100]")
    return not errors, errors


def _flatten(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out = {}
    for k, v in d.items():
        full = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            out.update(_flatten(v, full))
        else:
            out[full] = v
    return out
