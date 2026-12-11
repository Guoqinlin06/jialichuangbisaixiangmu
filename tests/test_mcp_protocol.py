"""MCP 协议合规性回归（验收 8.1 三形态）。

此前 tools/list 的 inputSchema.properties 直接塞示例字符串（"path"），
违反 MCP/JSON Schema 规范，真实客户端无法解析参数。现按示例值推断标准 schema。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lcv.mcp_server import CTX, handle, _input_schema, TOOLS, TOOL_IMPL  # noqa: E402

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


def test_all_seven_tools_callable():
    """七工具逐个实际调用（安全参数），不得抛异常/不得未实现。"""
    import tempfile
    with tempfile.TemporaryDirectory() as td:  # commit_fix产物隔离，不写outputs/
        fixed_out = str(Path(td) / "mcp_fixed.json")
        calls = {
            "graph_summary": {"graph": GRAPH, "level": "summary"},
            "graph_slice": {"graph": GRAPH, "by": "net", "value": "DQ0", "offset": 0, "limit": 5},
            "run_check": {"graph": GRAPH, "kind": "ddr-skew", "level": "summary"},
            "plan_fix": {"graph": GRAPH, "kind": "ddr-skew"},
            "commit_fix": {"graph": GRAPH, "kind": "ddr-skew", "output": fixed_out},
            "rollback": {"graph": GRAPH, "to": "nosuchhash"},
            "lock_objects": {"graph": GRAPH, "ids": ["t1"]},
        }
        try:
            for name, args in calls.items():
                r = handle({"jsonrpc": "2.0", "id": 10, "method": "tools/call",
                            "params": {"name": name, "arguments": args}})
                assert "error" not in r, f"{name}: {r.get('error')}"
                assert "result" in r, f"{name}: no result"
        finally:
            # CTX 是全局单例，锁对象/快照栈须复位，避免污染后续测试
            CTX.locked.clear()
            CTX.snapshots.clear()


def test_fix_tools_declare_supported_kinds():
    """plan_fix/commit_fix 的 schema 与 description 必须明示仅 ddr-skew 可修复。"""
    r = handle({"jsonrpc": "2.0", "id": 11, "method": "tools/list"})
    tools = {t["name"]: t for t in r["result"]["tools"]}
    for name in ("plan_fix", "commit_fix"):
        t = tools[name]
        assert t["inputSchema"]["properties"]["kind"]["enum"] == ["ddr-skew"]
        assert "ddr-skew" in t["description"]
        assert "return-path" in t["description"] or "检测" in t["description"]


def test_three_forms_consistent():
    """CLI/SDK/MCP 三形态对同一图应给出同一 net_count / 完整 hash。

    MCP 是有状态会话：前一个 commit_fix 会把内存图改为修复后版本，
    故这里显式重置 CTX 再从磁盘加载未修改的图，保证比对基准一致。
    """
    from lcv.sdk import LcvProject
    from lcv.graph import build_from_file
    CTX.graph, CTX.graph_path = None, ""
    CTX.locked.clear()
    CTX.snapshots.clear()
    sdk = LcvProject.load(GRAPH)
    cli_graph = build_from_file(GRAPH)
    # 用临时副本路径强制 CTX 重载（规避任何残留 graph_path 相等导致的内存图复用）
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        copy = str(Path(td) / "g.json")
        Path(copy).write_text(Path(GRAPH).read_text(encoding="utf-8"), encoding="utf-8")
        mcp = handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                      "params": {"name": "graph_summary", "arguments": {"graph": copy}}})
    mcp_data = json.loads(mcp["result"]["content"][0]["text"])
    expected = cli_graph.hash()
    assert sdk.summary()["hash"] == expected
    assert mcp_data["hash"] == expected
    assert sdk.summary()["metrics"]["net_count"] == mcp_data["metrics"]["net_count"] == 15
    assert sdk.summary()["hash_short"] == expected[:16] == mcp_data["hash_short"]
    assert set(TOOL_IMPL) == set(TOOLS)


def test_page_pagination_invariant_and_negative_clamp():
    """验收8.1三级上下文分页：负offset/limit须钳制, 不变量恒成立。"""
    from lcv.mcp_server import _page
    items = list(range(10))
    for off, lim in [(0, 3), (3, 3), (9, 3), (10, 3), (-2, 3), (0, 0), (0, -1), (-5, -5)]:
        p = _page(items, off, lim)
        assert p["offset"] >= 0 and p["limit"] >= 0
        assert len(p["items"]) + p["offset"] + p["remaining"] == p["total"], (off, lim, p)
        assert p["remaining"] <= p["total"]
        assert p["hint"] == ("more pages available" if p["offset"] + len(p["items"]) < p["total"]
                             else "end of list")


def test_graph_slice_region_branch():
    """验收8.1三级上下文：graph_slice 的 region 分支须正确切片（此前只测 net/layer）。"""
    from lcv.mcp_server import CTX, tool_graph_slice
    CTX.graph, CTX.graph_path = None, ""
    r = tool_graph_slice({"graph": GRAPH, "by": "region",
                          "value": "0,0,2000,2000", "offset": 0, "limit": 5})
    assert r["by"] == "region"
    page = r["page"]
    assert page["total"] > 0
    assert len(page["items"]) <= 5
    assert all("id" in it and "net" in it for it in page["items"])
    # 空区域应返回 0 项
    CTX.graph, CTX.graph_path = None, ""
    r2 = tool_graph_slice({"graph": GRAPH, "by": "region",
                           "value": "99999,99999,100000,100000"})
    assert r2["page"]["total"] == 0
    CTX.graph, CTX.graph_path = None, ""


def test_mcp_rollback_rejects_short_hash_prefix():
    """MCP rollback：短哈希前缀须拒绝，防止一个字符就'验证'通过。"""
    from lcv.mcp_server import CTX, tool_rollback
    CTX.graph, CTX.graph_path = None, ""
    CTX.load(str(Path(__file__).resolve().parents[1] / "outputs" / "case_a_before.json"))
    cur = CTX.graph.hash()
    r = tool_rollback({"to": cur[0]})  # 单字符
    assert r["ok"] is False
    assert "too short" in r["reason"]
    CTX.graph, CTX.graph_path = None, ""
