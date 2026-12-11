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


def _load_report(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"报告不是 JSON 对象: {p}")
    return data


def _context(report: dict[str, Any], max_chars: int = _MAX_CONTEXT_CHARS) -> str:
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [报告已截断，仅展示前部]"
    return text


def explain(report_path: str | Path, config: LLMConfig | None = None) -> LLMResult:
    """解读一份 lcv 检查报告。"""
    report = _load_report(report_path)
    return chat_completion([
        {"role": "system", "content": _SYSTEM_EXPLAIN},
        {"role": "user", "content": f"报告文件: {Path(report_path).name}\n\n{_context(report)}"},
    ], config)


def suggest(report_path: str | Path, config: LLMConfig | None = None) -> LLMResult:
    """基于报告给出修复建议。"""
    report = _load_report(report_path)
    return chat_completion([
        {"role": "system", "content": _SYSTEM_SUGGEST},
        {"role": "user", "content": f"报告文件: {Path(report_path).name}\n\n{_context(report)}"},
    ], config)


def ask(question: str, config: LLMConfig | None = None) -> LLMResult:
    """关于 lcv 工具的自然语言问答。"""
    if not question or not question.strip():
        raise ValueError("问题不能为空")
    return chat_completion([
        {"role": "system", "content": _SYSTEM_ASK},
        {"role": "user", "content": question.strip()},
    ], config)
