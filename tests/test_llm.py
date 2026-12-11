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


def test_list_models_dynamic_discovery():
    """GET /models 动态拉取全部模型（适配所有模型的核心，含ChatGPT全系列）。"""
    orig = lc._get_json
    captured = {}
    def fake_get(url, headers, timeout):
        captured.update(url=url, headers=headers)
        return {"object": "list", "data": [
            {"id": "gpt-5"}, {"id": "gpt-4o"}, {"id": "o3"}, {"id": "gpt-6.2-sol"}]}
    lc._get_json = fake_get
    try:
        ids = lc.list_models(LLMConfig(provider="openai", api_key="sk-x"))
        assert ids == ["gpt-5", "gpt-4o", "o3", "gpt-6.2-sol"]
        assert captured["url"] == "https://api.openai.com/v1/models"
        assert captured["headers"]["Authorization"] == "Bearer sk-x"
    finally:
        lc._get_json = orig


def test_list_models_malformed_and_no_key():
    """/models 畸形响应抛 parse；无 key 且 provider 明确时允许（本地/聚合）。"""
    orig = lc._get_json
    lc._get_json = lambda url, headers, timeout: {"unexpected": 1}
    try:
        try:
            lc.list_models(LLMConfig(provider="deepseek", api_key="k"))
            raise AssertionError("畸形响应应抛错")
        except LLMError as e:
            assert e.kind == "parse"
    finally:
        lc._get_json = orig


def test_arbitrary_model_name_passes_through():
    """任意模型名直通，不做白名单校验（覆盖所有模型含未来新模型）。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        r = chat_completion(
            [{"role": "user", "content": "hi"}],
            LLMConfig(provider="openai", api_key="k", model="gpt-future-999"))
        assert cap["payload"]["model"] == "gpt-future-999"
        assert r.model == "gpt-future-999"
    finally:
        lc._post_json = orig


def test_cli_models_action():
    """lcv ai models 离线列清单（含 OpenAI）；--live 由 test_list_models 覆盖。"""
    import subprocess
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    for k in [s.env_var for s in PROVIDERS.values()]:
        env.pop(k, None)  # 清空 key 保证离线分支
    r = subprocess.run([sys.executable, "-m", "lcv.cli", "ai", "models"],
                       cwd=root, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    assert r.returncode == 0, r.stderr[:200]
    assert "openai" in r.stdout and "gpt-4o-mini" in r.stdout
    assert "任意模型名" in r.stdout


def test_is_reasoning_model_classification():
    """推理模型判定：o系列/GPT-5/6全系列为真；gpt-4o/4.1与国产模型为假。"""
    from lcv.llm import is_reasoning_model
    for m in ("o1", "o3", "o3-mini", "o4-mini", "gpt-5", "gpt-5-mini",
              "gpt-5.6-sol", "gpt-6.2-sol", "GPT-5.1-Codex"):
        assert is_reasoning_model(m), m
    for m in ("gpt-4o", "gpt-4o-mini", "gpt-4.1", "deepseek-chat", "qwen-plus",
              "glm-4-plus", "moonshot-v1-8k", "Qwen/Qwen2.5-7B-Instruct"):
        assert not is_reasoning_model(m), m


def test_reasoning_model_drops_temperature_and_sets_effort():
    """推理模型请求体剔除 temperature（否则400），可选带 reasoning_effort。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        chat_completion([{"role": "user", "content": "hi"}],
                        LLMConfig(provider="openai", api_key="k", model="gpt-5"))
        assert "temperature" not in cap["payload"]
        chat_completion([{"role": "user", "content": "hi"}],
                        LLMConfig(provider="openai", api_key="k", model="o3",
                                  reasoning_effort="low"))
        assert "temperature" not in cap["payload"]
        assert cap["payload"]["reasoning_effort"] == "low"
    finally:
        lc._post_json = orig


def test_non_reasoning_keeps_temperature():
    """非推理模型保留 temperature（行为不变）。"""
    cap = {}
    orig = lc._post_json
    lc._post_json = _fake_post(cap)
    try:
        chat_completion([{"role": "user", "content": "hi"}],
                        LLMConfig(provider="openai", api_key="k", model="gpt-4o"))
        assert cap["payload"]["temperature"] == 0.2
    finally:
        lc._post_json = orig


def test_http400_temperature_fallback_retry():
    """服务端400报temperature不支持时，剔除采样参数重试一次再抛。"""
    calls = []
    def fake(url, payload, headers, timeout):
        calls.append(dict(payload))
        if len(calls) == 1:
            raise LLMError("HTTP 400", kind="http", status=400,
                           detail="Unsupported value: 'temperature' ... only default supported")
        return {"choices": [{"message": {"content": "retry ok"}}]}
    orig = lc._post_json
    lc._post_json = fake
    try:
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="openai", api_key="k",
                                      model="some-unknown-reasoning"))
        assert r.content == "retry ok"
        assert len(calls) == 2
        assert "temperature" in calls[0] and "temperature" not in calls[1]
    finally:
        lc._post_json = orig


def test_retry_on_transient_errors_only():
    """瞬时错误(429/5xx)重试，参数错误(400)不重试，max_retries=0禁用。"""
    import lcv.llm.client as lc
    orig_sleep, orig_post = lc.time.sleep, lc._post_json
    lc.time.sleep = lambda s: None  # 测试中不真等待
    def run(errors, cfg):
        calls = []
        seq = list(errors)
        def fake(url, p, h, t):
            calls.append(1)
            if seq:
                code = seq.pop(0)
                if code:
                    raise lc.LLMError("HTTP", kind="http", status=code)
            return {"choices": [{"message": {"content": "ok"}}]}
        lc._post_json = fake
        try:
            r = chat_completion([{"role": "user", "content": "hi"}], cfg)
            return len(calls), r.content
        finally:
            pass
    try:
        base = LLMConfig(provider="openai", api_key="k", model="gpt-4o")
        assert run([429, 429, None], base) == (3, "ok")   # 429 重试
        assert run([503, None], base) == (2, "ok")        # 5xx 重试
        no_retry = LLMConfig(provider="openai", api_key="k", model="gpt-4o", max_retries=0)
        try:
            run([429, None], no_retry)
            raise AssertionError("max_retries=0 应抛错")
        except lc.LLMError:
            pass
        # 400 不重试：用 mock 记录调用次数
        calls = []
        def fake400(url, p, h, t):
            calls.append(1)
            raise lc.LLMError("HTTP 400", kind="http", status=400,
                              detail="some other error")
        lc._post_json = fake400
        try:
            chat_completion([{"role": "user", "content": "hi"}], base)
        except lc.LLMError:
            pass
        assert len(calls) == 1, "400 不应重试"
    finally:
        lc.time.sleep, lc._post_json = orig_sleep, orig_post


def test_error_messages_redact_api_keys():
    """LLMError 用户可见消息须脱敏 API Key（服务端错误回显时不泄露到终端/日志）。"""
    from lcv.llm import LLMError, redact
    samples = [
        "HTTP 401: Authorization Bearer sk-abc123def456ghi unauthorized",
        "api_key=sk-SECRETVALUE12345 rejected",
        '{"error":"key sk-xyz789 leaked"}',
    ]
    for s in samples:
        assert "SECRETVALUE" not in redact(s)
        e = LLMError(s, kind="http")
        assert "sk-abc123def456ghi" not in str(e)
        assert "SECRETVALUE" not in str(e)
        assert "sk-xyz789" not in str(e)
    # 内部 detail 保留原始（供 400 参数兼容检测）
    e = LLMError("HTTP 400: temperature sk-secret", kind="http", status=400,
                 detail="Unsupported value: 'temperature' ...")
    assert "sk-secret" not in str(e)
    assert "temperature" in e.detail.lower()


def test_custom_endpoint_full_params_bypasses_env_probe():
    """自定义端点全套参数(base_url+api_key+model)无需 --provider/custom 也能用。"""
    saved = {s.env_var: os.environ.pop(s.env_var, None) for s in PROVIDERS.values()}
    orig = lc._post_json
    cap = {}
    lc._post_json = _fake_post(cap)
    try:
        r = chat_completion(
            [{"role": "user", "content": "hi"}],
            LLMConfig(api_key="sk-custom", base_url="https://gw.example.com/v1",
                      model="my-model"))
        assert r.provider == "custom" and r.content == "OK"
        assert cap["url"] == "https://gw.example.com/v1/chat/completions"
        assert cap["payload"]["model"] == "my-model"
        # 部分参数（缺 model）仍应失败，不误放行
        try:
            LLMConfig(api_key="sk-custom", base_url="https://gw.example.com/v1").resolved()
            raise AssertionError("缺 model 应报错")
        except LLMError as e:
            assert e.kind == "config"
    finally:
        lc._post_json = orig
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_real_http_protocol_against_local_server():
    """真实HTTP集成(本地server)：验证POST/GET路径、鉴权头、JSON协议正确。

    mock测不到协议层(urllib实际发的header/path/body)，本地server补这个盲区。
    """
    import json as _json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    cap = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            cap["post_path"] = self.path
            cap["post_body"] = _json.loads(self.rfile.read(n).decode("utf-8"))
            cap["post_auth"] = self.headers.get("Authorization")
            cap["post_ct"] = self.headers.get("Content-Type")
            resp = _json.dumps({"choices": [{"message": {"content": "real ok"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

        def do_GET(self):
            cap["get_path"] = self.path
            resp = _json.dumps({"data": [{"id": "gpt-5"}, {"id": "gpt-4o"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1"
    try:
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(api_key="sk-local", base_url=base, model="m1"))
        assert r.content == "real ok"
        assert cap["post_path"] == "/v1/chat/completions"
        assert cap["post_auth"] == "Bearer sk-local"
        assert "application/json" in cap["post_ct"]
        assert cap["post_body"]["model"] == "m1"
        ids = lc.list_models(LLMConfig(api_key="sk-local", base_url=base))
        assert ids == ["gpt-5", "gpt-4o"]
        assert cap["get_path"] == "/v1/models"
    finally:
        srv.shutdown()


def test_context_prioritizes_key_fields_on_truncation():
    """超长报告截断时优先保留结论字段；短报告保持原样。"""
    import json as _json
    from lcv.ai import _context, _MAX_CONTEXT_CHARS, _prioritize
    root = Path(__file__).resolve().parents[1]
    # 短报告：原样
    short = _json.loads((root / "outputs" / "check_ddr-skew.json").read_text(encoding="utf-8"))
    assert _context(short) == _json.dumps(short, ensure_ascii=False, indent=2)
    # 超长报告：结论字段前置
    long = _json.loads((root / "outputs" / "verify_report.json").read_text(encoding="utf-8"))
    ctx = _context(long, max_chars=2000)  # 强制截断
    assert len(ctx) < len(_json.dumps(long, ensure_ascii=False, indent=2))
    assert ctx.find('"interception"') >= 0 and ctx.find('"interception"') < 500
    assert "截断" in ctx  # 明确告知模型
    keys = list(_prioritize(long))
    assert keys.index("interception") < keys.index("stencil")


def test_data_disclosure_based_on_actual_endpoint():
    """数据披露须按实际端点是否本机判断，不能只看 provider 名字（fail-open）。"""
    from lcv.llm import is_local_endpoint
    # 本地 Ollama 默认端点 -> 不披露
    assert is_local_endpoint(LLMConfig(provider="ollama"))
    # 关键 fail-open：provider=ollama 但 base_url 指向云端 -> 必须披露
    assert not is_local_endpoint(LLMConfig(
        provider="ollama", base_url="https://api.cloud.example.com/v1", model="m"))
    # ollama + localhost -> 不披露
    assert is_local_endpoint(LLMConfig(
        provider="ollama", base_url="http://localhost:11434/v1"))
    # 显式 127.0.0.1 / ::1
    assert is_local_endpoint(base_url="http://127.0.0.1:8000/v1")
    assert is_local_endpoint(base_url="http://[::1]:8000/v1")
    # 云端 provider / 未知端点 -> 保守披露
    assert not is_local_endpoint(LLMConfig(provider="openai"))
    assert not is_local_endpoint(LLMConfig())  # auto 未定


def test_null_content_handling():
    """content=null 不得变成字符串'None'：有推理内容则提取，无则明确报错。"""
    orig = lc._post_json
    def with_msg(msg):
        lc._post_json = lambda url, p, h, t: {"choices": [{"message": msg}]}
        try:
            return chat_completion([{"role": "user", "content": "hi"}],
                                   LLMConfig(provider="openai", api_key="k", model="o3"))
        finally:
            pass
    try:
        assert with_msg({"content": "normal"}).content == "normal"
        r = with_msg({"content": None, "reasoning_content": "thinking"})
        assert "推理内容" in r.content and "thinking" in r.content
        try:
            with_msg({"content": None})
            raise AssertionError("content=null 且无推理应抛错")
        except LLMError as e:
            assert e.kind == "parse"
    finally:
        lc._post_json = orig


def test_usage_type_contract():
    """usage 须为 dict；网关返回非 dict 时归一为空 dict，守住类型契约。"""
    orig = lc._post_json
    def fake(url, p, h, t):
        return {"choices": [{"message": {"content": "ok"}}], "usage": "unexpected string"}
    lc._post_json = fake
    try:
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="openai", api_key="k", model="gpt-4o"))
        assert isinstance(r.usage, dict) and r.usage == {}
        assert isinstance(r.to_dict()["usage"], dict)
    finally:
        lc._post_json = orig


def test_auto_priority_prefers_domestic_over_openai():
    """auto 探测：国内模型优先于 OpenAI（与文档一致）；只有 OpenAI key 仍可用。"""
    saved = {s.env_var: os.environ.pop(s.env_var, None) for s in PROVIDERS.values()}
    try:
        os.environ["OPENAI_API_KEY"] = "sk-o"
        assert resolve_provider() == "openai"  # 只有 OpenAI 时可用
        os.environ["DEEPSEEK_API_KEY"] = "sk-d"
        assert resolve_provider() == "deepseek"  # 同时配时国内优先
        os.environ["ZHIPU_API_KEY"] = "sk-z"
        assert resolve_provider() == "deepseek"  # 国内间按优先级
        for k in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY", "ZHIPU_API_KEY"):
            os.environ.pop(k, None)
        assert resolve_provider() is None
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_nested_case_conclusions_survive_truncation():
    """嵌套案例报告(cases.B/D)截断时，每个案例的关键结论不得整体丢失。"""
    import json as _json
    from lcv.ai import _context, _MAX_CONTEXT_CHARS
    root = Path(__file__).resolve().parents[1]
    d = _json.loads((root / "outputs" / "advanced_report.json").read_text(encoding="utf-8"))
    ctx = _context(d)  # 默认上限即会截断
    assert len(ctx) <= _MAX_CONTEXT_CHARS + 100
    # 原样前截断会整体丢失 case D；摘要必须保留它的关键结论
    assert "cases.D" in ctx
    for k in ("drc_pass", "netlist_equiv", "locked_objects_intact"):
        assert k in ctx, k


def test_negative_max_retries_no_typeerror():
    """max_retries 负数不得导致 TypeError，等同 0(不重试)仍能正常发请求。"""
    orig = lc._post_json
    calls = []
    def fake(url, p, h, t):
        calls.append(1)
        return {"choices": [{"message": {"content": "ok"}}]}
    lc._post_json = fake
    try:
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="openai", api_key="k", model="gpt-4o",
                                      max_retries=-1))
        assert r.content == "ok" and len(calls) == 1
    finally:
        lc._post_json = orig


def test_nonpositive_timeout_rejected():
    """timeout_s 负数/0 须明确拒绝(config)，不让 urllib 抛 ValueError/非阻塞。"""
    for fn in (
        lambda: chat_completion([{"role": "user", "content": "hi"}],
                                LLMConfig(provider="openai", api_key="k", model="gpt-4o",
                                          timeout_s=-1)),
        lambda: lc.list_models(LLMConfig(provider="openai", api_key="k", timeout_s=0)),
    ):
        try:
            fn()
            raise AssertionError("非正 timeout 应报错")
        except LLMError as e:
            assert e.kind == "config"


def test_config_repr_hides_api_key():
    """LLMConfig 的 repr/str 不得泄露 api_key（防日志/异常链泄露）。"""
    cfg = LLMConfig(provider="openai", api_key="sk-supersecret12345", model="gpt-4o")
    assert "supersecret" not in repr(cfg)
    assert "supersecret" not in str(cfg)
    assert cfg.api_key == "sk-supersecret12345"  # 字段本身仍可用


def test_all_existing_reports_feed_ai_pipeline():
    """端到端：仓库所有现有报告都能被 explain/suggest 正确消费（本地假端点）。"""
    import json as _json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from lcv.ai import explain, suggest
    root = Path(__file__).resolve().parents[1]
    reports = sorted((root / "outputs").glob("check_*.json")) + [
        root / "outputs" / "advanced_report.json",
        root / "outputs" / "verify_report.json",
    ]
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = _json.loads(self.rfile.read(n).decode("utf-8"))
            received.append(body)
            resp = _json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = LLMConfig(provider="custom", api_key="k",
                    base_url=f"http://127.0.0.1:{srv.server_port}/v1", model="m")
    try:
        assert len(reports) >= 10
        for f in reports:
            for fn in (explain, suggest):
                r = fn(str(f), cfg)
                assert r.content == "ok"
        # 每份报告 × 2 能力 = 2×报告数 次请求，均带 system+user 两条消息
        assert len(received) == 2 * len(reports)
        assert all(len(b["messages"]) == 2 for b in received)
    finally:
        srv.shutdown()
