"""统一大模型适配层回归（纯 mock，不触发真实网络）。

验证：国内模型注册表、OpenAI 兼容请求构造、无 key 降级、响应解析、
AI 能力 prompt、MCP agent manifest。全部离线可跑，符合项目零依赖约束。
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import lcv.ai as ai  # noqa: E402
import lcv.llm.client as lc  # noqa: E402
from lcv.llm import (  # noqa: E402
    LLMConfig, LLMError, PROVIDERS, chat_completion, list_providers, resolve_provider,
)


def _fake_post(captured: dict, response: dict | None = None):
    def fn(url, payload, headers, timeout):
        captured.update(url=url, payload=payload, headers=headers, timeout=timeout)
        return response if response is not None else {
            "choices": [{"message": {"content": "OK"}}], "usage": {"total_tokens": 1}}
    return fn


def test_provider_registry_integrity():
    """11 家模型端点格式正确（含 OpenAI/ChatGPT；智谱v4/通义compatible-mode/豆包v3）。"""
    assert len(PROVIDERS) == 11
    assert PROVIDERS["openai"].base_url == "https://api.openai.com/v1"
    assert PROVIDERS["openai"].env_var == "OPENAI_API_KEY"
    assert PROVIDERS["openai"].default_model.startswith("gpt-")
    assert PROVIDERS["glm"].base_url.endswith("/api/paas/v4")
    assert "/compatible-mode/v1" in PROVIDERS["qwen"].base_url
    assert PROVIDERS["doubao"].base_url.endswith("/api/v3")
    assert PROVIDERS["kimi"].base_url == "https://api.moonshot.cn/v1"
    for name, spec in PROVIDERS.items():
        assert spec.base_url.startswith(("https://", "http://")), name
        assert spec.env_var and spec.default_model, name
    assert len(list_providers()) == len(PROVIDERS)


def test_no_key_degrades_cleanly(monkeypatch=None):
    """未配置 key 时抛 config 类 LLMError，不静默调用。"""
    saved = {s.env_var: os.environ.pop(s.env_var, None) for s in PROVIDERS.values()}
    try:
        assert resolve_provider() is None
        try:
            chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="deepseek", api_key=""))
            raise AssertionError("无 key 应抛 LLMError")
        except LLMError as e:
            assert e.kind == "config"
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_request_shape_and_endpoint_normalization():
    """请求体/鉴权头正确；误带 /chat/completions 的 base_url 不重复拼接。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        r = chat_completion(
            [{"role": "user", "content": "你好"}],
            LLMConfig(provider="glm", api_key="k", model="glm-4",
                      base_url="https://example.com/v1/chat/completions"))
        assert cap["url"] == "https://example.com/v1/chat/completions"
        assert cap["payload"]["model"] == "glm-4"
        assert cap["payload"]["messages"][0]["content"] == "你好"
        assert cap["payload"]["stream"] is False
        assert cap["headers"]["Authorization"] == "Bearer k"
        assert r.content == "OK" and r.provider == "glm"
    finally:
        lc._post_json = orig


def test_local_ollama_allows_empty_key():
    """本地 Ollama 无需真实 key（完全离线）。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="ollama", api_key=""))
        assert r.provider == "ollama"
        assert "Authorization" not in cap["headers"]
    finally:
        lc._post_json = orig


def test_malformed_response_raises_parse():
    """响应缺 choices 时抛 parse 类错误，不返回空串假装成功。"""
    orig = lc._post_json
    lc._post_json = _fake_post({}, response={"unexpected": 1})
    try:
        try:
            chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="deepseek", api_key="k"))
            raise AssertionError("畸形响应应抛 LLMError")
        except LLMError as e:
            assert e.kind == "parse"
    finally:
        lc._post_json = orig


def test_ai_prompts_include_report_and_capability():
    """explain/suggest 带报告上下文；ask 带工具能力说明。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        report = str(Path(__file__).resolve().parents[1] / "outputs" / "check_ddr-skew.json")
        ai.explain(report, LLMConfig(provider="ollama", model="q"))
        assert "summary" in cap["payload"]["messages"][1]["content"]
        assert "专家" in cap["payload"]["messages"][0]["content"]
        ai.suggest(report, LLMConfig(provider="ollama", model="q"))
        assert "建议" in cap["payload"]["messages"][0]["content"]
        ai.ask("怎么做 ERC 检查?", LLMConfig(provider="ollama", model="q"))
        assert "ERC" in cap["payload"]["messages"][0]["content"]
    finally:
        lc._post_json = orig


def test_mcp_agent_manifest_matches_tools_list():
    """agent manifest 的工具须与 MCP tools/list 同构（同名+inputSchema）。"""
    import lcv.mcp_server as mcp
    manifest = mcp.build_agent_manifest()
    listed = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in manifest["tools"]] == [t["name"] for t in listed]
    assert all("inputSchema" in t for t in manifest["tools"])
    assert manifest["protocol"] == "mcp-1.0"
    assert len(manifest["domestic_llm_providers"]) >= 8
