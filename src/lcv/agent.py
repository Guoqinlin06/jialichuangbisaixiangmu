"""Function Calling Agent：让大模型真正驱动 lcv 的检查/修复闭环。

与"被大模型调用"（MCP manifest，模型侧发起）不同，本模块在 lcv 内部把
MCP 七工具转成 OpenAI function calling 格式，模型可在对话中主动决定调用
哪个 lcv 工具；lcv 执行后把结果回喂模型，直到模型给出最终文本答复。

数据流披露（重要）：agent 会把工程图数据/检查结果通过工具参数与返回值
交给所配置的模型端点。本地 Ollama 不上传；云端 provider 会上传。
"""

from __future__ import annotations

import json
from typing import Any

from .llm import LLMConfig, LLMResult, chat_completion

_SYSTEM_AGENT = (
    "你是 lcv 版图验证助手，可通过工具对用户的工程执行确定性检查与修复。"
    "规则：1) 修复类工具先 plan_fix(Dry-Run+护栏)再 commit_fix，绝不跳过；"
    "2) 所有数值结论以工具返回为准，不自行编造；3) 调用工具后用中文向用户说明结果；"
    "4) 不需要工具时直接回答。工具参数从用户请求中提取，缺失则先向用户询问。"
)


def lcv_tools_as_openai() -> list[dict[str, Any]]:
    """把 MCP 七工具转成 OpenAI function calling 的 tools 定义。"""
    from .mcp_server import TOOLS, _input_schema
    return [
        {"type": "function",
         "function": {
             "name": name,
             "description": spec["description"],
             "parameters": _input_schema(spec["input"], spec.get("enums")),
         }}
        for name, spec in TOOLS.items()
    ]


def execute_tool_call(call: dict[str, Any]) -> dict[str, Any]:
    """执行单条 OpenAI tool_call，返回 lcv 工具结果（错误也结构化返回）。"""
    from .mcp_server import TOOL_IMPL
    name = (call.get("function") or {}).get("name", "")
    raw_args = (call.get("function") or {}).get("arguments", "{}")
    try:
        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
    except json.JSONDecodeError as e:
        return {"ok": False, "error": f"arguments 不是合法 JSON: {e}"}
    if name not in TOOL_IMPL:
        return {"ok": False, "error": f"unknown tool: {name}"}
    try:
        return TOOL_IMPL[name](args)
    except Exception as e:  # 工具失败结构化返回，不让 agent 崩溃
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


class AgentResult:
    """Agent 运行结果：最终文本 + 全程工具调用轨迹。"""

    def __init__(self, content: str, calls: list[dict[str, Any]],
                 traces: list[dict[str, Any]], rounds: int):
        self.content = content
        self.calls = calls
        self.traces = traces
        self.rounds = rounds

    def to_dict(self) -> dict[str, Any]:
        return {"content": self.content, "tool_calls": self.calls,
                "traces": self.traces, "rounds": self.rounds}


def run_agent(user_request: str, config: LLMConfig | None = None, *,
              graph_path: str | None = None, max_rounds: int = 6) -> AgentResult:
    """运行一次 tool-calling 对话闭环。

    max_rounds 限制模型→工具→模型的循环次数，防止无限调用。
    模型最终给出文本（无 tool_calls）时结束。
    """
    if not user_request or not user_request.strip():
        raise ValueError("用户请求不能为空")
    if max_rounds <= 0:
        raise ValueError("max_rounds 必须大于 0")

    from .mcp_server import CTX
    if graph_path:
        CTX.load(graph_path)
    else:
        CTX.ensure()

    tools = lcv_tools_as_openai()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _SYSTEM_AGENT},
        {"role": "user", "content": user_request.strip()},
    ]
    all_calls: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    final_content = ""
    rounds = 0

    for rounds in range(1, max_rounds + 1):
        result: LLMResult = chat_completion(messages, config, tools=tools)
        if not result.has_tool_calls:
            final_content = result.content
            break
        # assistant 消息须原样带回 tool_calls（OpenAI 协议要求）
        messages.append({"role": "assistant", "content": result.content or "",
                         "tool_calls": result.tool_calls})
        for call in result.tool_calls:
            all_calls.append(call)
            tool_result = execute_tool_call(call)
            traces.append({"call": call, "result": tool_result})
            call_id = call.get("id") or ""
            messages.append({
                "role": "tool", "tool_call_id": call_id,
                "content": json.dumps(tool_result, ensure_ascii=False),
            })
    else:
        final_content = ("[达到最大工具轮次仍未给出最终答复；"
                         f"已执行 {len(all_calls)} 次工具调用，请查看 traces]")

    return AgentResult(final_content, all_calls, traces, rounds=rounds)
