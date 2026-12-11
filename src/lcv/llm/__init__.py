"""统一大模型适配层（OpenAI 兼容协议，纯标准库）。

让 lcv 既能"调用国内大模型"（报告解读/修复建议/问答），也能让国内大模型的
Agent 通过 MCP 调用 lcv。适配层只依赖 urllib，符合项目零第三方依赖约束。

设计原则：
  - 配置驱动：预置国内主流模型端点注册表，用户只填 api_key + 选 model；
  - 可覆盖：任何未预置的 OpenAI 兼容模型可通过 base_url/model 传入；
  - 可降级：未配置 key 时功能禁用并明确披露，绝不影响核心工具链；
  - 数据披露：调用模型会把报告数据发往第三方，必须在 CLI 输出中明示。
"""

from .client import (  # noqa: F401
    LLMConfig, LLMError, LLMResult, PROVIDERS, chat_completion,
    config_from_env, default_config, is_local_endpoint, is_reasoning_model,
    list_models, list_providers, redact, resolve_provider,
)

__all__ = [
    "LLMConfig", "LLMError", "LLMResult", "PROVIDERS", "chat_completion",
    "config_from_env", "default_config", "is_local_endpoint", "is_reasoning_model",
    "list_models", "list_providers", "redact", "resolve_provider",
]
