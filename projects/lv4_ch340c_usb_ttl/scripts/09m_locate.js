// 精确定位：违规对象 primitiveId → 焊盘/线段归属
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 400));
}
// 焊盘 id 映射
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padMap = {};
for (const c of comps) {
  const ref = c.getState_Designator();
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    padMap[q.primitiveId] = { ref, num: q.padNumber, net: q.net, x: +(+q.x).toFixed(1), y: +(+q.y).toFixed(1), pad: q.pad };
  }
}
const det = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const vs = (det.violations || []).map((v) => {
  const o1 = typeof v.obj1 === 'string' ? v.obj1 : v.obj1?.primitiveId;
  const o2 = typeof v.obj2 === 'string' ? v.obj2 : v.obj2?.primitiveId;
  return { type: v.errorType, o1t: v.obj1Type, o2t: v.obj2Type, min: v.minDistance, o1id: o1, o2id: o2, o1per: padMap[o1] || null, o2per: padMap[o2] || null };
});
// y≈630 附近的线段
const near = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l) continue;
  const xs = [l.x1, l.x2], ys = [l.y1, l.y2];
  if (Math.max(...ys) > 615 && Math.min(...ys) < 645 && Math.max(...xs) > 570 && Math.min(...xs) < 660)
    near.push({ id, net: l.net, layer: l.layer, p: [[+l.x1.toFixed(1), +l.y1.toFixed(1)], [+l.x2.toFixed(1), +l.y2.toFixed(1)]], w: l.lineWidth });
}
// 附近的过孔
const vnear = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v && v.x > 550 && v.x < 680 && v.y > 600 && v.y < 660) vnear.push({ net: v.net, x: +(+v.x).toFixed(1), y: +(+v.y).toFixed(1) });
}
// J1 全部焊盘
const j1 = Object.values(padMap).filter((x) => x.ref === 'J1');
return { vs, near, vnear, j1 };
