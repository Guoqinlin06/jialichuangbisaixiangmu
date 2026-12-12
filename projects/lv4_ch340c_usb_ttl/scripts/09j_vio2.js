// 定位剩余 8 条违规：导出对象全字段 + 相关线段
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 400));
}
const det = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const vs = (det.violations || []).map((v) => ({
  type: v.errorType, o1t: v.obj1Type, o2t: v.obj2Type, min: v.minDistance, clr: v.clearance,
  pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null,
  o1: v.obj1 ? JSON.parse(JSON.stringify(v.obj1, (k, x) => (typeof x === 'object' && x && x.primitiveType ? undefined : x))) : null,
  o2: v.obj2 ? JSON.parse(JSON.stringify(v.obj2, (k, x) => (typeof x === 'object' && x && x.primitiveType ? undefined : x))) : null,
}));
// 该区域内的线段
const near = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l) continue;
  if (l.x1 > 540 && l.x1 < 700 && l.y1 > 590 && l.y1 < 680) near.push({ id, net: l.net, layer: l.layer, x1: +(+l.x1).toFixed(1), y1: +(+l.y1).toFixed(1), x2: +(+l.x2).toFixed(1), y2: +(+l.y2).toFixed(1), w: l.lineWidth });
}
// 该区域内的过孔
const vias = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v && v.x > 540 && v.x < 700 && v.y > 590 && v.y < 680) vias.push({ net: v.net, x: +(+v.x).toFixed(1), y: +(+v.y).toFixed(1) });
}
return { vs, near, vias };
