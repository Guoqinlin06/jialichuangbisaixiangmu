"""SDK 可选 AI 能力回归（本地假端点，无真实网络）。"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.llm import LLMConfig, LLMError  # noqa: E402
from lcv.sdk import LcvProject  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _fake_config():
    """启动本地假端点，返回 (cfg, received, shutdown)。"""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            received.append(json.loads(self.rfile.read(n).decode("utf-8")))
            resp = json.dumps({"choices": [{"message": {"content": "SDK-AI-OK"}}]}).encode()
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
    return cfg, received, srv.shutdown


def test_sdk_ai_methods():
    cfg, received, shutdown = _fake_config()
    try:
        p = LcvProject.load(str(ROOT / "outputs" / "case_a_before.json"))
        p.check("ddr-skew")
        assert p.explain_ai("ddr-skew", cfg).content == "SDK-AI-OK"
        assert p.suggest_ai("ddr-skew", cfg).content == "SDK-AI-OK"
        assert p.explain_ai(config=cfg).content == "SDK-AI-OK"  # kind=None=全部
        assert p.ask_ai("hi", cfg).content == "SDK-AI-OK"
        assert len(received) == 4
        assert all(len(b["messages"]) == 2 for b in received[:3])
    finally:
        shutdown()


def test_sdk_ai_requires_check():
    p = LcvProject.load(str(ROOT / "outputs" / "case_a_before.json"))
    try:
        p.explain_ai("ddr-skew", LLMConfig())
        raise AssertionError("未 check 应报错")
    except ValueError as e:
        assert "check" in str(e)
    try:
        p.check("ddr-skew")
        p.explain_ai("impedance", LLMConfig())
        raise AssertionError("未 check 的 kind 应报错")
    except ValueError as e:
        assert "impedance" in str(e)


def test_sdk_ask_ai_multi_turn():
    cfg, received, shutdown = _fake_config()
    try:
        p = LcvProject.load(str(ROOT / "outputs" / "case_a_before.json"))
        p.ask_ai("追问", cfg, history=[("Q1", "A1"), ("Q2", "A2")])
        msgs = received[-1]["messages"]
        assert len(msgs) == 6  # system + 2*(user,assistant) + user
        assert [m["role"] for m in msgs] == [
            "system", "user", "assistant", "user", "assistant", "user"]
        assert msgs[-1]["content"] == "追问"
    finally:
        shutdown()


def test_sdk_ai_no_key_degrades():
    saved = {s.env_var: os.environ.pop(s.env_var, None) for s in __import__("lcv.llm", fromlist=["PROVIDERS"]).PROVIDERS.values()}
    try:
        p = LcvProject.load(str(ROOT / "outputs" / "case_a_before.json"))
        p.check("ddr-skew")
        try:
            p.explain_ai("ddr-skew", LLMConfig(provider="deepseek"))
            raise AssertionError("无 key 应抛 LLMError")
        except LLMError as e:
            assert e.kind == "config"
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
