"""OpenAI 兼容大模型统一客户端（urllib 实现，零第三方依赖）。

国内主流大模型基本都提供 OpenAI 兼容的 /chat/completions 端点，差异只在
base_url / 环境变量名 / 默认模型名 / 版本号路径。注册表把这些差异收敛，
调用方只需选 provider（或传自定义 base_url+model）。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

# 端点经公开文档核对（2026-12-11）。注意智谱是 /api/paas/v4（非 v1），
# 通义必须带 /compatible-mode，豆包模型名需填 ep- 接入点 ID。
@dataclass(frozen=True)
class ProviderSpec:
    key: str                 # 注册名
    label: str               # 中文显示名
    base_url: str            # OpenAI 兼容 base_url（不含 /chat/completions）
    env_var: str             # 读取 api_key 的环境变量名
    default_model: str       # 默认模型名（豆包为占位，需用户覆盖）
    note: str = ""           # 披露/提示


PROVIDERS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec(
        "openai", "OpenAI（ChatGPT / GPT）", "https://api.openai.com/v1",
        "OPENAI_API_KEY", "gpt-4o-mini",
        "OpenAI 官方端点；ChatGPT 消费端与 API 是两套，需 platform.openai.com 的 API Key"),
    "deepseek": ProviderSpec(
        "deepseek", "DeepSeek 深度求索", "https://api.deepseek.com/v1",
        "DEEPSEEK_API_KEY", "deepseek-chat"),
    "qwen": ProviderSpec(
        "qwen", "通义千问（阿里百炼）", "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "DASHSCOPE_API_KEY", "qwen-plus", "base_url 必须带 /compatible-mode"),
    "kimi": ProviderSpec(
        "kimi", "Kimi（月之暗面）", "https://api.moonshot.cn/v1",
        "MOONSHOT_API_KEY", "moonshot-v1-8k"),
    "glm": ProviderSpec(
        "glm", "智谱 GLM", "https://open.bigmodel.cn/api/paas/v4",
        "ZHIPU_API_KEY", "glm-4-plus", "路径是 v4，不是 v1"),
    "doubao": ProviderSpec(
        "doubao", "豆包（火山方舟）", "https://ark.cn-beijing.volces.com/api/v3",
        "ARK_API_KEY", "ep-your-endpoint-id", "模型名填方舟控制台的 ep- 接入点 ID"),
    "wenxin": ProviderSpec(
        "wenxin", "文心一言（百度千帆）", "https://qianfan.baidubce.com/v2",
        "QIANFAN_API_KEY", "ernie-4.0-8k-latest", "千帆 OpenAI 兼容端点"),
    "hunyuan": ProviderSpec(
        "hunyuan", "腾讯混元", "https://api.hunyuan.cloud.tencent.com/v1",
        "HUNYUAN_API_KEY", "hunyuan-turbo"),
    "minimax": ProviderSpec(
        "minimax", "MiniMax", "https://api.minimax.chat/v1",
        "MINIMAX_API_KEY", "MiniMax-Text-01"),
    "siliconflow": ProviderSpec(
        "siliconflow", "硅基流动（多厂商聚合）", "https://api.siliconflow.cn/v1",
        "SILICONFLOW_API_KEY", "Qwen/Qwen2.5-7B-Instruct",
        "一个 key 覆盖多家模型，model 填聚合平台模型 ID"),
    "ollama": ProviderSpec(
        "ollama", "Ollama（本地）", "http://localhost:11434/v1",
        "OLLAMA_API_KEY", "qwen2.5", "本地模型无需真实 key；完全离线，不上传数据"),
}


class LLMError(Exception):
    """大模型调用失败（配置错误 / 网络错误 / 服务端错误）。"""
    def __init__(self, message: str, *, kind: str = "error"):
        super().__init__(message)
        self.kind = kind  # config | network | http | parse


@dataclass
class LLMConfig:
    provider: str = "auto"
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    timeout_s: float = 60.0
    temperature: float = 0.2

    def resolved(self) -> tuple[str, str, str]:
        """返回 (base_url, api_key, model)，未配置 key 抛 LLMError(config)。"""
        if self.provider == "auto":
            picked = resolve_provider()
            if picked is None:
                raise LLMError(
                    "未检测到任何大模型 API Key。请设置环境变量（如 DEEPSEEK_API_KEY），"
                    "或用 --provider 指定并用 --api-key 传入；本地 Ollama 可用 --provider ollama。",
                    kind="config")
            self.provider = picked
        spec = PROVIDERS.get(self.provider)
        base = self.base_url or (spec.base_url if spec else "")
        key = self.api_key or (os.environ.get(spec.env_var, "") if spec else "")
        model = self.model or (spec.default_model if spec else "")
        if not base or not model:
            raise LLMError(
                f"provider={self.provider} 缺少 base_url 或 model，请用 --base-url/--model 指定",
                kind="config")
        # 本地 Ollama 允许空 key；其余必须提供
        if not key and self.provider != "ollama":
            raise LLMError(
                f"provider={self.provider} 未配置 API Key（环境变量 {spec.env_var if spec else '?'}）",
                kind="config")
        return base, key, model


@dataclass
class LLMResult:
    content: str
    provider: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"content": self.content, "provider": self.provider,
                "model": self.model, "usage": self.usage}


def resolve_provider() -> str | None:
    """自动探测：按注册表顺序返回第一个配置了 key 的 provider。"""
    for name, spec in PROVIDERS.items():
        if os.environ.get(spec.env_var):
            return name
    return None


def list_providers() -> list[dict[str, str]]:
    """列出所有预置 provider（供 CLI/文档展示）。"""
    return [{"name": s.key, "label": s.label, "base_url": s.base_url,
             "env_var": s.env_var, "default_model": s.default_model,
             "key_configured": bool(os.environ.get(s.env_var)),
             "note": s.note} for s in PROVIDERS.values()]


def config_from_env(**overrides: Any) -> LLMConfig:
    """从环境变量构造配置，overrides 覆盖（CLI 参数优先）。"""
    cfg = LLMConfig()
    for k, v in overrides.items():
        if v not in (None, ""):
            setattr(cfg, k, v)
    return cfg


def default_config() -> LLMConfig:
    return LLMConfig()


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str],
               timeout_s: float) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        raise LLMError(f"HTTP {e.code}: {detail}", kind="http") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"网络错误: {e}", kind="network") from e
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise LLMError(f"响应不是合法 JSON: {body[:200]}", kind="parse") from e


def chat_completion(
    messages: list[dict[str, str]],
    config: LLMConfig | None = None,
    *,
    temperature: float | None = None,
) -> LLMResult:
    """调用 OpenAI 兼容 /chat/completions，返回 LLMResult。

    messages 形如 [{"role":"system","content":"..."},{"role":"user","content":"..."}]。
    不传 config 时从环境变量自动探测。
    """
    cfg = config or default_config()
    base, key, model = cfg.resolved()
    # 端点归一化：用户/注册表给的 base_url 不含 /chat/completions；若误带则去掉避免重复
    url = base.rstrip("/")
    if url.endswith("/chat/completions"):
        url = url[: -len("/chat/completions")]
    url = url.rstrip("/") + "/chat/completions"

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": cfg.temperature if temperature is None else temperature,
        "stream": False,
    }
    resp = _post_json(url, payload, headers, cfg.timeout_s)
    try:
        content = resp["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"响应缺少 choices[0].message.content: {str(resp)[:300]}",
                       kind="parse") from e
    return LLMResult(content=str(content), provider=cfg.provider, model=model,
                     usage=resp.get("usage") or {})
