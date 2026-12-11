"""工具主动调用大模型：报告解读 / 修复建议 / 自然语言问答。

把 lcv 的结构化报告作为上下文喂给 OpenAI 兼容的大模型，输出可读建议。
这是**可选能力**：未配置 API Key 时明确禁用，不影响核心工具链。

数据披露（重要）：explain/suggest 会把所选报告的内容发送到用户配置的第三方
大模型端点。本地 Ollama 不上传数据；云端 provider 会上传报告文本。
CLI 每次调用都会打印这条披露，不静默上传。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .llm import LLMConfig, LLMResult, chat_completion

# 系统提示：约束模型只基于给定数据回答，不编造工程数据
_SYSTEM_EXPLAIN = (
    "你是 PCB 版图信号完整性/电源完整性专家。用户会给你一份 lcv 工具的检查报告(JSON)。"
    "请用简体中文、面向硬件工程师解读：1) 报告说明了什么；2) 哪些指标超限/违规及其物理含义；"
    "3) 可能的根因。只基于给定数据，不编造未提供的数值；不确定处明确说明。"
)
_SYSTEM_SUGGEST = (
    "你是 PCB 版图修复专家。基于给定的 lcv 检查报告(JSON)，给出可执行的修复建议清单："
    "按优先级列出每条建议，说明改什么、改多少、预期效果，并指出哪些需要人工复核。"
    "只基于给定数据，不编造数值。用简体中文。"
)
_SYSTEM_ASK = (
    "你是 lcv 工具的助手。lcv 是嘉立创EDA 版图验证与修复工具链：一次构图多求解器共享，"
    "提供阻抗(DDR/SI/PDN/热/EMI/BGA)、跨分割回流、ERC/DRC、五类制造文件核验、ECO 局部重布等检查，"
    "全部本地运行。回答用户关于该工具用法与检查项的问题，简洁准确，用简体中文。"
    "若问题超出工具能力，如实说明。"
)
# 喂给模型的报告最大字符数（防止超上下文/泄露过多数据）
_MAX_CONTEXT_CHARS = 12000

# 结论性字段：超长截断时优先保留，避免模型只看到明细、漏掉违规结论。
# verify_report 的 stencil 在 19000+ 字符处，无脑前截断会整体丢失。
_KEY_FIELDS = (
    "summary", "interception", "detected", "violations", "over_limit_count",
    "total_violations", "failed_metrics", "allow_write_back", "reason", "ok",
    "stats", "margin_ps", "comparison", "flight_time_violations",
)


def _prioritize(report: dict[str, Any]) -> dict[str, Any]:
    """把结论性字段排到前面，明细字段置后（超长截断时结论不被丢）。"""
    head = {k: report[k] for k in _KEY_FIELDS if k in report}
    tail = {k: v for k, v in report.items() if k not in head}
    return {**head, **tail}


def _load_report(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"报告不是 JSON 对象: {p}")
    return data


# 结论性标量字段名：尾部摘要只保留这些，确保被截断的案例仍有关键结论
_CONCLUSION_KEYS = ("pass", "passed", "ok", "equiv", "intact", "violation",
                    "rate_pct", "improvement", "drc_pass", "netlist_equiv",
                    "locked_objects_intact", "status", "result")


def _tail_summary(report: dict[str, Any], limit: int = 1500) -> str:
    """为超长报告生成紧凑尾部摘要：每个顶层容器子项的 key + 结论性标量。

    解决 `{"cases": {"B": {...9999字...}, "D": {...}}}` 这类嵌套报告：
    原样前截断会整体丢失最后一个 case，模型不知道它存在。摘要保证每个
    子项至少有其关键结论(bool/pass/equiv等)。
    """
    def collect_conclusions(node: dict[str, Any], depth: int = 0) -> dict[str, Any]:
        """递归收集结论性标量（限制深度 4，避免深层明细淹没摘要）。"""
        found: dict[str, Any] = {}
        if depth > 4:
            return found
        for k, v in node.items():
            if isinstance(v, dict):
                found.update(collect_conclusions(v, depth + 1))
            elif isinstance(v, (bool, int, float, str)) and len(str(v)) < 60 \
                    and any(token in k.lower() for token in _CONCLUSION_KEYS):
                found[k] = v
        return found

    lines: list[str] = []
    for top_key, top_val in report.items():
        if not isinstance(top_val, dict):
            continue
        for sub_key, sub_val in top_val.items():
            if not isinstance(sub_val, dict):
                continue
            conclusions = collect_conclusions(sub_val)
            if conclusions:
                lines.append(f"  {top_key}.{sub_key}: "
                             + json.dumps(conclusions, ensure_ascii=False))
    summary = "\n".join(lines)
    if len(summary) > limit:
        summary = summary[:limit] + "\n  ... [摘要已截断]"
    return summary


def _context(report: dict[str, Any], max_chars: int = _MAX_CONTEXT_CHARS) -> str:
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if len(text) <= max_chars:
        return text  # 短报告保持原样
    # 超长：结论字段前置 + 尾部摘要(保证每个嵌套案例的关键结论不丢) + 明确披露
    prioritized = json.dumps(_prioritize(report), ensure_ascii=False, indent=2)
    summary = _tail_summary(report)
    tail = "\n... [报告超长已截断：部分明细已省略]"
    if summary:
        tail += ("\n[被截断部分的结论摘要——每个案例的关键结论：]\n" + summary)
    tail += "\n[以上判断请基于已展示部分及此摘要]"
    # 预留尾部摘要空间，主文截断相应缩短
    budget = max(0, max_chars - len(tail))
    return prioritized[:budget] + tail


def explain_report(report: dict[str, Any], label: str = "",
                   config: LLMConfig | None = None) -> LLMResult:
    """解读一份报告 dict（SDK 直接传；CLI 走 explain() 文件版）。"""
    return chat_completion([
        {"role": "system", "content": _SYSTEM_EXPLAIN},
        {"role": "user", "content": f"报告: {label}\n\n{_context(report)}"},
    ], config)


def suggest_report(report: dict[str, Any], label: str = "",
                   config: LLMConfig | None = None) -> LLMResult:
    """基于报告 dict 给出修复建议。"""
    return chat_completion([
        {"role": "system", "content": _SYSTEM_SUGGEST},
        {"role": "user", "content": f"报告: {label}\n\n{_context(report)}"},
    ], config)


def explain(report_path: str | Path, config: LLMConfig | None = None) -> LLMResult:
    """解读一份 lcv 检查报告（文件版）。"""
    report = _load_report(report_path)
    return explain_report(report, Path(report_path).name, config)


def suggest(report_path: str | Path, config: LLMConfig | None = None) -> LLMResult:
    """基于报告给出修复建议（文件版）。"""
    report = _load_report(report_path)
    return suggest_report(report, Path(report_path).name, config)


def ask(question: str, config: LLMConfig | None = None,
        history: list[tuple[str, str]] | None = None) -> LLMResult:
    """关于 lcv 工具的自然语言问答。

    history 为 [(用户问题, 模型回答), ...] 的多轮上下文，用于追问；
    为 None/空时退化为单轮（CLI 行为不变）。
    """
    if not question or not question.strip():
        raise ValueError("问题不能为空")
    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_ASK}]
    for q, a in (history or []):
        messages.append({"role": "user", "content": str(q)})
        messages.append({"role": "assistant", "content": str(a)})
    messages.append({"role": "user", "content": question.strip()})
    return chat_completion(messages, config)
