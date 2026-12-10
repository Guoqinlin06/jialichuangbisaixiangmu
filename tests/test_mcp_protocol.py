"""MCP 协议合规性回归（验收 8.1 三形态）。

此前 tools/list 的 inputSchema.properties 直接塞示例字符串（"path"），
违反 MCP/JSON Schema 规范，真实客户端无法解析参数。现按示例值推断标准 schema。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.mcp_server import handle, _input_schema, TOOLS, TOOL_IMPL  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GRAPH = str(ROOT / "outputs" / "case_a_before.json")


def test_initialize_protocol():
    r = handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert r["result"]["protocolVersion"] == "2024-11-05"
    assert r["result"]["serverInfo"]["name"] == "lcv"
    assert "tools" in r["result"]["capabilities"]


def test_tools_list_seven_tools():
    r = handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = r["result"]["tools"]
    assert len(tools) == 7
    assert {t["name"] for t in tools} == set(TOOLS)


def test_input_schema_is_valid_json_schema():
    r = handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    for t in r["result"]["tools"]:
        schema = t["inputSchema"]
        assert schema["type"] == "object"
        for name, prop in schema["properties"].items():
            assert isinstance(prop, dict), f"{t['name']}.{name} 不是 schema 对象"
            assert "type" in prop, f"{t['name']}.{name} 缺 type"


def test_enum_and_required_inferred():
    schema = _input_schema({"graph": "path", "level": "summary|slice|detail"})
    assert schema["properties"]["graph"]["type"] == "string"
    assert schema["properties"]["level"]["enum"] == ["summary", "slice", "detail"]
    assert schema["required"] == ["graph"]
    assert _input_schema({"offset": 0, "ids": ["id"]})["properties"]["offset"]["type"] == "integer"
    assert _input_schema({"ids": ["id"]})["properties"]["ids"]["type"] == "array"


def test_tools_call_graph_summary():
    r = handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "graph_summary", "arguments": {"graph": GRAPH}}})
    assert "result" in r, r
    content = r["result"]["content"][0]["text"]
    data = json.loads(content)
    assert data["hash"] and data["metrics"]["net_count"] == 15


def test_three_forms_consistent():
    """CLI/SDK/MCP 三形态对同一图应给出同一 net_count / 完整 hash。"""
    from lcv.sdk import LcvProject
    from lcv.graph import build_from_file
    sdk = LcvProject.load(GRAPH)
    cli_graph = build_from_file(GRAPH)
    mcp = handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                  "params": {"name": "graph_summary", "arguments": {"graph": GRAPH}}})
    mcp_data = json.loads(mcp["result"]["content"][0]["text"])
    expected = cli_graph.hash()
    assert sdk.summary()["hash"] == expected
    assert mcp_data["hash"] == expected
    assert sdk.summary()["metrics"]["net_count"] == mcp_data["metrics"]["net_count"] == 15
    assert sdk.summary()["hash_short"] == expected[:16] == mcp_data["hash_short"]
    assert set(TOOL_IMPL) == set(TOOLS)
