"""真实 EDA 会话的双通道交叉校验（立项核心机制的实测落地）。

通道 A：eda.pcb_Primitive* 图元 get 接口（export_graph.js）
通道 B：eda.pcb_Net.getAllNetsName/getNetLength + pcb_Primitive*.getAllPrimitiveId
        （channel_b_export.js）

两条通道走 EDA 内部**不同的数据接口**，互不复用结果，因此比对有交叉校验意义。
此前双通道门禁只能用"同一份 JSON 图"或"制造包代替离线通道"，这是首次在真实
工程上用两条独立 API 路径做实测。

用法：
  lceda-pro invoke --session <id> --code-file probe/export_graph.js      → A
  lceda-pro invoke --session <id> --code-file probe/channel_b_export.js  → B
  python -m lcv.dual_channel_live --channel-a A.json --channel-b B.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .dual_channel import compare_graphs, DualChannelGate
from .graph.builder import graph_from_json
from .graph.model import SemanticGraph, Stackup, Layer, Material, Net, Track, Via, Pour


def channel_b_to_graph(raw: dict[str, Any]) -> SemanticGraph:
    """把通道 B 的指标摘要转成可比对语义图（聚合级，无逐条几何）。"""
    m = raw.get("metrics", {})
    st = Stackup(layers=[Layer(1, "L1", "signal", 1.6, Material("FR4", 4.5))])
    g = SemanticGraph("channel-b-aggregate", st, source="eda_channel_b")
    g.nets = [Net(n) for n in raw.get("nets", [])]
    # 通道 B 只提供聚合线长，用一条等长合成线承载指标（披露：非逐条几何）
    total = float(m.get("net_length_sum") or 0)
    if total > 0:
        g.tracks = [Track("agg_line", "", 1, 0, 0, total, 0, 6)]
    g.vias = [Via(f"agg_v{i}", "", i * 10, 0, 24, 12)
              for i in range(int(m.get("via_count") or 0))]
    g.components = []  # 通道 B 只返回 id 数组，器件数入 meta
    g.meta = {"aggregate_only": True,
              "component_count_from_channel_b": m.get("component_count"),
              "note": "通道B为聚合指标视图，无逐条几何/铜皮面积"}
    return g


def live_cross_check(channel_a_envelope: dict[str, Any],
                     channel_b_envelope: dict[str, Any],
                     *, geometry_tolerance_pct: float = 2.0) -> dict[str, Any]:
    """对真实会话两通道导出结果做门禁比对。"""
    a_raw = channel_a_envelope["value"]["graph"]
    b_raw = channel_b_envelope["value"]
    g_a = graph_from_json(a_raw)
    g_b = channel_b_to_graph(b_raw)
    gate: DualChannelGate = compare_graphs(
        g_a, g_b, geometry_tolerance_pct=geometry_tolerance_pct)
    ma, mb = g_a.metrics(), g_b.metrics()
    return {
        "channel_a": {"source": "eda_primitive_get", "metrics": ma},
        "channel_b": {"source": "eda_net_and_id_api", **b_raw.get("metrics", {})},
        "gate": gate.to_dict(),
        "cross_check_passed": gate.allow_write_back,
        "disclosure": {
            "method": "two independent EDA API paths on the same live project",
            "channel_b_limitation": "aggregate metrics; no per-primitive geometry / pour area",
            "metric_alignment": {
                "line_count": f"{len(g_a.tracks)} vs {b_raw['metrics'].get('line_count')}",
                "track_total_length_mil": f"{round(ma['track_total_length_mil'],2)} vs {b_raw['metrics'].get('net_length_sum')}",
            },
        },
    }


def live_cross_check_from_files(a: str | Path, b: str | Path, **kwargs) -> dict[str, Any]:
    a_env = json.loads(Path(a).read_text(encoding="utf-8"))
    b_env = json.loads(Path(b).read_text(encoding="utf-8"))
    return live_cross_check(a_env, b_env, **kwargs)
