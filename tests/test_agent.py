"""Function Calling Agent 回归（本地假端点，无真实网络）。"""
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.agent import (AgentResult, execute_tool_call, lcv_tools_as_openai,
                       run_agent)  # noqa: E402
from lcv.llm import LLMConfig, LLMResult, chat_completion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GRAPH = str(ROOT / "outputs" / "case_a_before.json")


def test_tools_definition_from_mcp():
    tools = lcv_tools_as_openai()
    assert len(tools) == 7
    assert all(t["type"] == "function" and "parameters" in t["function"] for t in tools)
    names = {t["function"]["name"] for t in tools}
    assert {"graph_summary", "run_check", "plan_fix", "commit_fix"} <= names


def test_chat_completion_passes_tools_and_parses_calls():
    import lcv.llm.client as lc
    cap = {}
    orig = lc._post_json
    def fake(url, payload, headers, timeout):
        cap["payload"] = payload
        return {"choices": [{"message": {
            "content": None,
            "tool_calls": [{"id": "c1", "type": "function",
                            "function": {"name": "graph_summary",
                                         "arguments": "{}"}}],
        }}]}
    lc._post_json = fake
    try:
        tools = lcv_tools_as_openai()
        r = chat_completion([{"role": "user", "content": "hi"}],
                            LLMConfig(provider="openai", api_key="k", model="gpt-4o"),
                            tools=tools, tool_choice="auto")
        assert cap["payload"]["tools"] == tools
        assert cap["payload"]["tool_choice"] == "auto"
        assert r.has_tool_calls and r.tool_calls[0]["id"] == "c1"
        assert r.content == ""  # 纯工具调用文本为空，不报 parse 错
    finally:
        lc._post_json = orig


def test_execute_tool_call_ok_and_error():
    ok = execute_tool_call({"function": {
        "name": "graph_summary",
        "arguments": json.dumps({"graph": GRAPH, "level": "summary"})}})
    assert "error" not in ok and "hash" in ok
    bad = execute_tool_call({"function": {"name": "no_such_tool", "arguments": "{}"}})
    assert bad["ok"] is False and "unknown tool" in bad["error"]
    malformed = execute_tool_call({"function": {"name": "graph_summary", "arguments": "not json"}})
    assert malformed["ok"] is False and "JSON" in malformed["error"]


def test_run_agent_full_loop():
    state = {"n": 0, "seen": []}
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n).decode("utf-8"))
            state["seen"].append(body)
            state["n"] += 1
            if state["n"] == 1:
                assert "tools" in body
                msg = {"role": "assistant", "content": "",
                       "tool_calls": [{"id": "call_1", "type": "function",
                         "function": {"name": "graph_summary",
                                      "arguments": json.dumps({"graph": GRAPH, "level": "summary"})}}]}
            else:
                assert body["messages"][-1]["role"] == "tool"
                msg = {"role": "assistant", "content": "已完成"}
            resp = json.dumps({"choices": [{"message": msg}]}).encode()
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
        result = run_agent("总结工程", cfg, graph_path=GRAPH)
        assert isinstance(result, AgentResult)
        assert result.content == "已完成"
        assert len(result.calls) == 1 and len(result.traces) == 1
        assert "hash" in result.traces[0]["result"]
        assert result.rounds == 2
        assert result.to_dict()["rounds"] == 2
    finally:
        srv.shutdown()


def test_run_agent_input_bounds():
    try:
        run_agent("", LLMConfig(), graph_path=GRAPH)
        raise AssertionError("空请求应报错")
    except ValueError:
        pass
    try:
        run_agent("hi", LLMConfig(), graph_path=GRAPH, max_rounds=0)
        raise AssertionError("max_rounds=0 应报错")
    except ValueError:
        pass
