// Lv.4 导出：PCB 语义图（先读 PCB）+ BOM（切到原理图读器件属性）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const pcbTab = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(pcbTab);
await eda.dmt_EditorControl.activateDocument(pcbTab);
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1000));
const st = (o, m, d) => { try { return o && typeof o[m] === 'function' ? o[m]() : d; } catch (e) { return d; } };
// 多边形源数组解析：['R',x,y,w,h,rot,r] 矩形 / [x,y,'L',x,y,...] 折线
// 矩形 (x,y) 为左上角，范围 x..x+w、y-h..y（板坐标 Y 向上为正）
const parsePoly = (src) => {
  const out = [];
  const a = Array.isArray(src) ? src : (src && Array.isArray(src.polygon) ? src.polygon : null);
  if (!a) return out;
  if (a[0] === 'R') {
    const [, x, y, w, h] = a;
    out.push([x, y - h], [x + w, y - h], [x + w, y], [x, y], [x, y - h]);
  } else if (a[0] === 'CIRCLE') {
    const [, cx, cy, r] = a;
    for (let i = 0; i <= 16; i++) { const t = (i / 16) * Math.PI * 2; out.push([cx + r * Math.cos(t), cy + r * Math.sin(t)]); }
  } else {
    for (let i = 0; i < a.length; i++) {
      if (typeof a[i] === 'number' && typeof a[i + 1] === 'number') { out.push([a[i], a[i + 1]]); i++; }
    }
  }
  return out;
};

// ---------- PCB 语义图（PCB 文档需处于激活态） ----------
const g = {
  name: p.friendlyName || 'lv4',
  stackup: {
    layers: [
      { id: 1, name: 'TOP', kind: 'signal', thickness: 0.035, copper_oz: 1.0 },
      { id: 2, name: 'BOTTOM', kind: 'signal', thickness: 0.035, copper_oz: 1.0 },
    ],
    board_thickness_mm: 1.6, reference_impedance_ohms: null,
  },
  components: [], nets: [], tracks: [], vias: [], pours: [], outline: [], source: 'cli', meta: {},
};

for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) || []) {
  const o = await eda.pcb_PrimitiveLine.get(id);
  if (!o) continue;
  g.tracks.push({
    id, net: st(o, 'getState_Net', ''), layer: st(o, 'getState_Layer', 1),
    x1: st(o, 'getState_StartX', 0), y1: st(o, 'getState_StartY', 0),
    x2: st(o, 'getState_EndX', 0), y2: st(o, 'getState_EndY', 0),
    width: st(o, 'getState_LineWidth', 10), locked: !!st(o, 'getState_PrimitiveLock', false),
  });
}
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) || []) {
  const o = await eda.pcb_PrimitiveVia.get(id);
  if (!o) continue;
  g.vias.push({
    id, net: st(o, 'getState_Net', ''), x: st(o, 'getState_X', 0), y: st(o, 'getState_Y', 0),
    diameter: st(o, 'getState_Diameter', 24), drill: st(o, 'getState_HoleDiameter', 12),
  });
}
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) {
  const o = await eda.pcb_PrimitivePour.get(id);
  if (!o) continue;
  const coords = [];
  for (const q of parsePoly(st(o, 'getState_ComplexPolygon', null))) coords.push(q[0], q[1]);
  g.pours.push({
    id, net: st(o, 'getState_Net', ''), layer: st(o, 'getState_Layer', 1), polygon: coords,
    priority: st(o, 'getState_PourPriority', 0), name: st(o, 'getState_PourName', ''),
  });
}
for (const id of (await eda.pcb_PrimitivePolyline.getAllPrimitiveId().catch(() => [])) || []) {
  const o = await eda.pcb_PrimitivePolyline.get(id);
  if (!o) continue;
  if (st(o, 'getState_Layer', -1) !== 11) continue;
  for (const q of parsePoly(st(o, 'getState_Polygon', null))) g.outline.push(q[0], q[1]);
}
for (const id of (await eda.pcb_PrimitiveComponent.getAllPrimitiveId().catch(() => [])) || []) {
  const o = await eda.pcb_PrimitiveComponent.get(id);
  if (!o) continue;
  const ps = (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)) || [];
  g.components.push({
    ref: st(o, 'getState_Designator', ''), x: st(o, 'getState_X', 0), y: st(o, 'getState_Y', 0),
    rotation: st(o, 'getState_Rotation', 0), layer: st(o, 'getState_Layer', 1),
    pins: ps.map((q) => ({ number: q.padNumber, num: q.padNumber, net: q.net, x: q.x, y: q.y })),
  });
}
g.components.sort((a, b) => a.ref.localeCompare(b.ref));
const netNames = (await eda.pcb_Net.getAllNetsName().catch(() => [])) || [];
g.nets = netNames.map((n) => ({ name: String(n), net_class: 'default' }));

// ---------- BOM：切到原理图读器件属性 ----------
const tab2 = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab2);
await eda.dmt_EditorControl.activateDocument(tab2);
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const bom = [];
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  const pr = v.properties || {};
  bom.push({
    ref: v.designator,
    lcscName: pr['LCSC Part Name'] || null,
    c: pr['Supplier Part'] || null,
    mfr: pr['Manufacturer'] || null,
    mfrPart: pr['Manufacturer Part'] || null,
    footprint: pr['Supplier Footprint'] || null,
    partClass: pr['JLCPCB Part Class'] || null,
    datasheet: pr['Datasheet'] || null,
    desc: pr['Description'] || null,
    pins: (v.pins || []).map((x) => x.pinNumber + ':' + x.pinName),
  });
}
bom.sort((a, b) => a.ref.localeCompare(b.ref));

return { bom, graph: g };
