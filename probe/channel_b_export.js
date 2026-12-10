// 双通道交叉校验 · 通道 B（独立 API 路径）
// 通道 A = export_graph.js（EDA 图元 get 接口）
// 通道 B = 本脚本：PCB_Net.getAllNets / getAllPrimitivesByNet + 各类 getAllPrimitiveId
// 两条通道走 EDA 内部不同数据接口，互不复用，用于立项"双通道构图后比对关键指标"。
const r = { ok: true, channel: "eda_channel_b", metrics: {}, nets: [], primitives: {} };

try {
  // 网络层：用 PCB_Net 独立接口取网络及网络长度
  const names = await eda.pcb_Net.getAllNetsName();
  r.nets = names || [];
  r.metrics.net_count = r.nets.length;
  let totalLen = 0;
  for (const name of r.nets) {
    try {
      const len = await eda.pcb_Net.getNetLength(name);
      totalLen += (typeof len === "number" ? len : (len && len.value) || 0);
    } catch (e) { /* 单网络失败不中断 */ }
  }
  r.metrics.net_length_sum = round(totalLen);

  // 图元层：用各类 getAllPrimitiveId 独立取图元数
  const comp = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
  const lines = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  const vias = await eda.pcb_PrimitiveVia.getAllPrimitiveId();
  const regions = await eda.pcb_PrimitiveRegion.getAllPrimitiveId();
  r.metrics.component_count = comp ? comp.length : 0;
  r.metrics.line_count = lines ? lines.length : 0;
  r.metrics.via_count = vias ? vias.length : 0;
  r.metrics.region_count = regions ? regions.length : 0;
  r.primitives = {
    component_ids: (comp || []).slice(0, 40),
    line_ids: (lines || []).slice(0, 40),
    via_ids: (vias || []).slice(0, 40),
  };
} catch (e) {
  r.ok = false;
  r.error = String(e && e.stack || e);
}
function round(x) { return Math.round(x * 1000) / 1000; }
return r;
