// 语义图导出：从当前激活的 PCB 文档读取全部图元，输出统一 JSON。
// 用法：lceda-pro invoke --session <id> --code-file probe/export_graph.js
// 输出约定：return 对象的 value = { ok:true, graph:{...} }
// 坐标单位 mil（EDA API 实测）。图元 getState_* 方法见 api-docs/methods/*.json。

const g = {
  name: '', stackup: { layers: [], board_thickness_mm: 1.6, reference_impedance_ohms: null },
  components: [], nets: [], tracks: [], vias: [], pours: [], outline: [], source: 'cli', meta: {}
};

// 1. 工程信息
const p = await eda.dmt_Project.getCurrentProjectInfo();
g.name = p.friendlyName || p.name || 'untitled';

// 2. PCB 图元
const safe = async (fn, dflt) => { try { return await fn(); } catch (e) { return dflt; } };
const state = (obj, method, dflt) => {
  try { return obj && typeof obj[method] === 'function' ? obj[method]() : dflt; }
  catch (e) { return dflt; }
};

// 走线
const lineIds = await safe(() => eda.pcb_PrimitiveLine.getAllPrimitiveId(), []) || [];
for (const id of lineIds) {
  const o = await safe(() => eda.pcb_PrimitiveLine.get(id), null);
  if (!o) continue;
  g.tracks.push({
    id, net: state(o, 'getState_Net', ''), layer: state(o, 'getState_Layer', 1),
    x1: state(o, 'getState_StartX', 0), y1: state(o, 'getState_StartY', 0),
    x2: state(o, 'getState_EndX', 0), y2: state(o, 'getState_EndY', 0),
    width: state(o, 'getState_LineWidth', 10), locked: !!state(o, 'getState_PrimitiveLock', false)
  });
}

// 过孔
const viaIds = await safe(() => eda.pcb_PrimitiveVia.getAllPrimitiveId(), []) || [];
for (const id of viaIds) {
  const o = await safe(() => eda.pcb_PrimitiveVia.get(id), null);
  if (!o) continue;
  g.vias.push({
    id, net: state(o, 'getState_Net', ''),
    x: state(o, 'getState_X', 0), y: state(o, 'getState_Y', 0),
    diameter: state(o, 'getState_Diameter', 24), drill: state(o, 'getState_HoleDiameter', 12),
    locked: !!state(o, 'getState_PrimitiveLock', false)
  });
}

// 覆铜
const pourIds = await safe(() => eda.pcb_PrimitivePour.getAllPrimitiveId(), []) || [];
for (const id of pourIds) {
  const o = await safe(() => eda.pcb_PrimitivePour.get(id), null);
  if (!o) continue;
  const poly = state(o, 'getState_ComplexPolygon', null);
  let coords = [];
  if (poly && typeof poly.discretize === 'function') {
    try {
      const pts = poly.discretize();
      if (Array.isArray(pts)) for (const q of pts) { coords.push(q.x, q.y); }
    } catch (e) {}
  }
  g.pours.push({
    id, net: state(o, 'getState_Net', ''), layer: state(o, 'getState_Layer', 1),
    polygon: coords, priority: state(o, 'getState_PourPriority', 0),
    fill_method: String(state(o, 'getState_PourFillMethod', 'solid')),
    locked: !!state(o, 'getState_PrimitiveLock', false)
  });
}

// 板框
const polyIds = await safe(() => eda.pcb_PrimitivePolyline.getAllPrimitiveId(), []) || [];
for (const id of polyIds) {
  const o = await safe(() => eda.pcb_PrimitivePolyline.get(id), null);
  if (!o) continue;
  const layer = state(o, 'getState_Layer', -1);
  if (layer !== 11) continue;  // BOARD_OUTLINE = 11
  const poly = state(o, 'getState_Polyline', null);
  if (poly && typeof poly.discretize === 'function') {
    try {
      const pts = poly.discretize();
      if (Array.isArray(pts)) for (const q of pts) { g.outline.push(q.x, q.y); }
    } catch (e) {}
  }
}

// 器件（PCB 层）
const compIds = await safe(() => eda.pcb_PrimitiveComponent.getAllPrimitiveId(), []) || [];
for (const id of compIds) {
  const o = await safe(() => eda.pcb_PrimitiveComponent.get(id), null);
  if (!o) continue;
  g.components.push({
    ref: state(o, 'getState_Designator', ''), footprint: state(o, 'getState_Footprint', ''),
    value: state(o, 'getState_Value', ''), x: state(o, 'getState_X', 0),
    y: state(o, 'getState_Y', 0), rotation: state(o, 'getState_Rotation', 0),
    layer: state(o, 'getState_Layer', 1), pins: [], id
  });
}

// 网络名
const netNames = await safe(() => eda.pcb_Net.getAllNetsName(), []) || [];
g.nets = netNames.map(n => ({ name: String(n), net_class: 'default' }));

return { ok: true, graph: g };
