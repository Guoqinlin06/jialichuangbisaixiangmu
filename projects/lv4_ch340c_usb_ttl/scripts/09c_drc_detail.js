// 导出 DRC 明细（含坐标/对象 id）与全部焊盘，用于按坐标整改布线
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}

// 焊盘（带父器件位号）
const comps = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const compObjs = await eda.pcb_PrimitiveComponent.get(comps);
const pads = [];
for (const c of compObjs) {
  const ref = c.getState_Designator?.() || '?';
  const cid = c.getState_PrimitiveId();
  for (const q of ((await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid)) || [])) {
    pads.push({
      ref, num: q.padNumber, net: q.net,
      x: +(+q.x).toFixed(1), y: +(+q.y).toFixed(1),
      pad: q.pad, hole: q.hole, layer: q.layer, id: q.primitiveId,
    });
  }
}

// 线段 / 过孔
const lines = ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).map((id) => id);
const lineDump = [];
for (const id of lines) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (l) lineDump.push({ id, net: l.net, layer: l.layer, x1: +(+l.x1).toFixed(1), y1: +(+l.y1).toFixed(1), x2: +(+l.x2).toFixed(1), y2: +(+l.y2).toFixed(1), w: l.lineWidth });
}
const vias = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v) vias.push({ id, net: v.net, x: +(+v.x).toFixed(1), y: +(+v.y).toFixed(1) });
}

// DRC 明细
const det = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const vios = (det?.violations || []).map((v) => ({
  rule: v.ruleName, type: v.errorType,
  o1: v.obj1Type, o2: v.obj2Type,
  p1: v.obj1 ? { x: +(+v.obj1.x).toFixed(1), y: +(+v.obj1.y).toFixed(1) } : (v.position || null),
  p2: v.obj2 ? { x: +(+v.obj2.x).toFixed(1), y: +(+v.obj2.y).toFixed(1) } : null,
  pos: v.position ? { x: +(+v.position.x).toFixed(1), y: +(+v.position.y).toFixed(1) } : null,
  min: v.minDistance !== undefined ? +(+v.minDistance).toFixed(3) : null,
  clr: v.clearance !== undefined ? +(+v.clearance).toFixed(5) : null,
  expl: v.explanation,
  keys: Object.keys(v),
}));

return { padCount: pads.length, lineCount: lineDump.length, viaCount: vias.length, pads, lines: lineDump, vias, vioCount: vios.length, vios };
