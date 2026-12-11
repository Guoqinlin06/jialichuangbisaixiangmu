"""OpenAI 兼容大模型统一客户端（urllib 实现，零第三方依赖）。

国内主流大模型基本都提供 OpenAI 兼容的 /chat/completions 端点，差异只在
base_url / 环境变量名 / 默认模型名 / 版本号路径。注册表把这些差异收敛，
调用方只需选 provider（或传自定义 base_url+model）。
"""

from __future__ import annotations

import json
import os
import re
import time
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


def redact(text: str) -> str:
    """脱敏：屏蔽 API Key / Bearer token，防止服务端错误回显时泄露到终端/日志。"""
    if not text:
        return text
    # sk-... / Bearer xxx / 常见 api_key=xxx、authorization: xxx
    text = re.sub(r"(?i)(Bearer\s+)[A-Za-z0-9._-]+", r"\1***", text)
    text = re.sub(r"\bsk-[A-Za-z0-9._-]{6,}", "sk-***", text)
    text = re.sub(r"(?i)((?:api[_-]?key|authorization)\s*[:=]\s*)[A-Za-z0-9._-]{6,}",
                  r"\1***", text)
    return text


class LLMError(Exception):
    """大模型调用失败（配置错误 / 网络错误 / 服务端错误）。

    用户可见的 message 已脱敏；原始错误体存 detail 仅供内部参数兼容检测，不打印。
    """
    def __init__(self, message: str, *, kind: str = "error",
                 status: int | None = None, detail: str = ""):
        super().__init__(redact(message))
        self.kind = kind  # config | network | http | parse
        self.status = status  # HTTP 状态码（用于 400 参数兼容重试）
        self.detail = detail  # 原始错误体（内部用，脱敏消息见 str(self)）


@dataclass
class LLMConfig:
    provider: str = "auto"
    api_key: str = field(default="", repr=False)  # repr 隐藏密钥，防日志/异常链泄露
    base_url: str = ""
    model: str = ""
    timeout_s: float = 60.0
    temperature: float = 0.2
    reasoning_effort: str = ""  # 推理模型专用：low/medium/high；空=不发送
    max_retries: int = 2        # 瞬时错误(429/5xx/网络)重试次数；0=不重试

    def resolved(self) -> tuple[str, str, str]:
        """返回 (base_url, api_key, model)，未配置 key 抛 LLMError(config)。"""
        # 自定义端点全套（base_url + api_key + model）直接用，不依赖环境变量探测：
        # 用户按文档给私有网关/未预置模型传全套参数时，不应被 auto 探测拦住。
        if self.provider == "auto" and self.base_url and self.api_key and self.model:
            self.provider = "custom"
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
        # timeout 必须为正：0/负数会让 urllib 变非阻塞或抛 ValueError
        if self.timeout_s <= 0:
            raise LLMError(
                f"timeout_s={self.timeout_s} 无效，必须大于 0（秒）", kind="config")
        return base, key, model


@dataclass
class LLMResult:
    content: str
    provider: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    # function calling: 模型请求调用的工具列表（OpenAI 格式）
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)

    def to_dict(self) -> dict[str, Any]:
        d = {"content": self.content, "provider": self.provider,
             "model": self.model, "usage": self.usage}
        if self.tool_calls:
            d["tool_calls"] = self.tool_calls
        return d


# auto 探测优先级：国内云端模型优先，OpenAI（境外）次之，本地最后。
# 显式常量而非依赖 dict 插入顺序：注册顺序变化也不改变 auto 语义。
# 理由：项目定位国内 EDA 工具，同时配多家 key 时默认走国内（数据合规/成本），
# 需要 ChatGPT 时显式 --provider openai。
_AUTO_PRIORITY = (
    "deepseek", "qwen", "kimi", "glm", "doubao", "wenxin", "hunyuan",
    "minimax", "siliconflow", "openai", "ollama",
)


def resolve_provider() -> str | None:
    """自动探测：按显式优先级返回第一个配置了 key 的 provider。"""
    for name in _AUTO_PRIORITY:
        spec = PROVIDERS.get(name)
        if spec and os.environ.get(spec.env_var):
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


# 推理模型前缀：o1/o3/o4 系列 + gpt-5/gpt-6 全系列（含 mini/nano/pro/codex 变体）。
# 用正则锚定开头 + 分隔符，避免把 gpt-4o（含字母 o 但非推理模型）误判。
_REASONING_RE = re.compile(
    r"^(?:o[134](?:-[a-z0-9]+)*|gpt-[56](?:[.\d]*(?:-[a-z0-9]+)*)?)$",
    re.IGNORECASE,
)


def is_local_endpoint(config: LLMConfig | None = None, *, base_url: str = "") -> bool:
    """实际请求端点是否本机（127.0.0.1/localhost/::1）——决定是否需数据披露。

    不能只看 provider 名字：`--provider ollama --base-url <云端>` 会发往远端，
    此时必须披露。以实际解析的 base_url 为准。无副作用（不修改 config）。
    """
    url = base_url or (_base_url(config) if config else "")
    if not url:
        return False  # 未知端点按"非本地"处理，保守披露
    authority = re.sub(r"^[a-zA-Z]+://", "", url).split("/")[0]
    if authority.startswith("["):  # IPv6: [::1]:8000
        host = authority[1:].split("]")[0]
    else:
        host = authority.split(":")[0]
    return host.lower() in ("localhost", "127.0.0.1", "::1")


def is_reasoning_model(model: str) -> bool:
    """是否为拒绝 temperature/top_p 等采样参数的推理模型。

    OpenAI o 系列与 GPT-5/6 全系列对采样参数返回 400（unsupported_value/
    unsupported_parameter）；调用这些模型必须剔除采样字段。经多来源文档核对
    （2026-12-11），判定按模型 ID 前缀，未来新变体（gpt-5.6-sol 等）也能覆盖。
    """
    return bool(_REASONING_RE.match((model or "").strip()))


def _base_url(config: LLMConfig) -> str:
    """归一化 base_url：去掉可能误带的 /chat/completions 或 /models 后缀。"""
    base = config.base_url or (PROVIDERS[config.provider].base_url
                               if config.provider in PROVIDERS else "")
    url = base.rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
            break
    return url.rstrip("/")


def _api_key(config: LLMConfig) -> str:
    if config.api_key:
        return config.api_key
    spec = PROVIDERS.get(config.provider)
    return os.environ.get(spec.env_var, "") if spec else ""


def _read_json_response(url: str, req: urllib.request.Request,
                        timeout_s: float) -> dict[str, Any]:
    if timeout_s <= 0:
        raise LLMError(f"timeout_s={timeout_s} 无效，必须大于 0", kind="config")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        raise LLMError(f"HTTP {e.code}: {detail}", kind="http",
                       status=e.code, detail=detail) from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"网络错误: {e}", kind="network") from e
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise LLMError(f"响应不是合法 JSON: {body[:200]}", kind="parse") from e


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str],
               timeout_s: float) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    return _read_json_response(url, req, timeout_s)


def _get_json(url: str, headers: dict[str, str], timeout_s: float) -> dict[str, Any]:
    req = urllib.request.Request(url, method="GET")
    for k, v in headers.items():
        req.add_header(k, v)
    return _read_json_response(url, req, timeout_s)


def list_models(config: LLMConfig | None = None) -> list[str]:
    """从 OpenAI 兼容 GET /models 实时拉取该账号可用的全部模型 ID。

    这是"适配所有模型"的权威来源：模型名更新再快，也以平台实时返回为准。
    国内各家（DeepSeek/智谱/百炼/方舟/硅基流动）与 OpenAI 官方均支持此端点。
    """
    cfg = config or default_config()
    # 自定义端点（base_url+api_key，无需 model）直接用，不依赖环境变量探测：
    # 与 resolved() 的全套参数路径对称；列模型本就不需要 model 参数。
    if cfg.provider == "auto" and cfg.base_url and cfg.api_key:
        cfg.provider = "custom"
    if cfg.provider == "auto":
        picked = resolve_provider()
        if picked is None:
            raise LLMError("未检测到任何模型 API Key，无法拉取实时模型列表", kind="config")
        cfg.provider = picked
    base = _base_url(cfg)
    if not base:
        raise LLMError(f"provider={cfg.provider} 缺少 base_url", kind="config")
    key = _api_key(cfg)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    resp = _get_json(base + "/models", headers, cfg.timeout_s)
    data = resp.get("data")
    if not isinstance(data, list):
        raise LLMError(f"/models 响应缺少 data 数组: {str(resp)[:200]}", kind="parse")
    ids = [str(item["id"]) for item in data
           if isinstance(item, dict) and item.get("id")]
    return ids


def _is_retryable(e: LLMError) -> bool:
    """是否瞬时错误（值得重试）：429 限流、5xx 服务端临时错误、网络错误。

    400/401/403 是参数/配置错误，重试无意义（400 的参数兼容由调用方专门处理）。
    """
    if e.kind == "network":
        return True
    if e.kind == "http" and e.status is not None:
        return e.status == 429 or 500 <= e.status < 600
    return False


def _send_with_retry(url: str, payload: dict[str, Any], headers: dict[str, str],
                     cfg: LLMConfig) -> dict[str, Any]:
    """发送请求，对瞬时错误做指数退避重试（0.5s/1s…）。"""
    last: LLMError | None = None
    # 负数重试次数会导致 range 空循环 + raise None(TypeError)：钳到 0(不重试)。
    retries = max(0, cfg.max_retries)
    for attempt in range(retries + 1):
        try:
            return _post_json(url, payload, headers, cfg.timeout_s)
        except LLMError as e:
            last = e
            if attempt < retries and _is_retryable(e):
                time.sleep(0.5 * (2 ** attempt))  # 0.5s, 1s, 2s…
                continue
            raise
    # 循环至少执行一次，理论不可达；保留兜底避免 raise None
    raise last if last is not None else LLMError("发送失败", kind="error")


def chat_completion(
    messages: list[dict[str, str]],
    config: LLMConfig | None = None,
    *,
    temperature: float | None = None,
    tools: list[dict[str, Any]] | None = None,
    tool_choice: str | dict[str, Any] | None = None,
) -> LLMResult:
    """调用 OpenAI 兼容 /chat/completions，返回 LLMResult。

    messages 形如 [{"role":"system","content":"..."},{"role":"user","content":"..."}]。
    tools 为 OpenAI function calling 工具定义；传入后模型可返回 tool_calls，
    解析到 LLMResult.tool_calls。不传 config 时从环境变量自动探测。
    """
    cfg = config or default_config()
    _, _, model = cfg.resolved()  # 校验配置（key/model 存在性）；模型名不做白名单校验
    url = _base_url(cfg) + "/chat/completions"
    key = _api_key(cfg)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    payload: dict[str, Any] = {
        "model": model,  # 任意模型名直通（含从 /models 拉到的最新 ID），不校验白名单
        "messages": messages,
        "stream": False,
    }
    # 推理模型（o 系列/GPT-5/6 全系列）拒绝 temperature/top_p，传了会 400。
    # 按模型名自动剔除采样参数；可选改传 reasoning_effort（多来源文档一致建议）。
    if is_reasoning_model(model):
        if cfg.reasoning_effort:
            payload["reasoning_effort"] = cfg.reasoning_effort
    else:
        payload["temperature"] = cfg.temperature if temperature is None else temperature
    # function calling：工具定义原样透传（各平台 tool schema 略有差异，不改写）
    if tools:
        payload["tools"] = tools
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice
    try:
        resp = _send_with_retry(url, payload, headers, cfg)
    except LLMError as e:
        # 兜底：部分模型（如聚合平台的推理模型）名字不匹配前缀规则，服务端 400
        # 报 temperature/top_p 不支持。此时剔除采样参数重试一次，再失败才抛出。
        unsupported = ("temperature" in e.detail.lower() or "top_p" in e.detail.lower()) \
            if e.status == 400 else False
        if unsupported and "temperature" in payload:
            payload.pop("temperature", None)
            resp = _send_with_retry(url, payload, headers, cfg)
        else:
            raise
    try:
        message = resp["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"响应缺少 choices[0].message: {str(resp)[:300]}",
                       kind="parse") from e
    # function calling 响应可带 tool_calls 且 content 为 null——这是正常情况
    tool_calls = message.get("tool_calls") or []
    if not isinstance(tool_calls, list):
        tool_calls = []
    content = message.get("content")
    # 推理模型有时只给 reasoning_content、content 为 null；不能 str(None)='None' 糊弄用户
    if content is None:
        reasoning = message.get("reasoning_content")
        if reasoning:
            content = f"[模型的正式回复为空，以下为其推理内容]\n{reasoning}"
        elif not tool_calls:
            raise LLMError("模型返回 content 为空且无推理内容（可能被安全策略拦截或达到输出上限）",
                           kind="parse")
        else:
            content = ""  # 纯工具调用，文本为空是正常的
    # usage 声明为 dict；某些网关返回字符串/列表，归一为空 dict 守住类型契约。
    usage = resp.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    return LLMResult(content=str(content), provider=cfg.provider, model=model,
                     usage=usage, tool_calls=tool_calls)
