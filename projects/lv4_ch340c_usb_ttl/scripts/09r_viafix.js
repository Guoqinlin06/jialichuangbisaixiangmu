// 删除与焊盘过近的地过孔及其搭接线，保持连通性
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const log = {};
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padsAll = [];
for (const c of comps) {
  const ref = c.getState_Designator();
  const rot = ((((c.getState_Rotation?.() || 0) % 180) + 180) % 180);
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const sh = q.pad || []; const a = sh[1] || 0, b = sh[2] != null ? sh[2] : a;
    padsAll.push({ ref, num: String(q.padNumber), net: q.net || '', x: +q.x, y: +q.y, ax: (rot === 90 ? b : a) / 2, ay: (rot === 90 ? a : b) / 2 });
  }
}
// 每个 GND 过孔到异网络焊盘的最小间距
const bad = [];
const gndVias = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (!v || v.net !== 'GND') continue;
  const x = +v.x, y = +v.y, r = (+v.diameter || 24) / 2;
  let dmin = Infinity, worst = null;
  for (const p of padsAll) {
    if (p.net === 'GND') continue;
    const dx = Math.max(0, Math.abs(x - p.x) - p.ax), dy = Math.max(0, Math.abs(y - p.y) - p.ay);
    const d = Math.hypot(dx, dy) - r;
    if (d < dmin) { dmin = d; worst = p.ref + '.' + p.num; }
  }
  gndVias.push({ id, x, y, dmin: +dmin.toFixed(1), worst });
  if (dmin < 6.2) bad.push({ id, x, y, dmin: +dmin.toFixed(1), worst });
}
log.badVias = bad;
log.gndVias = gndVias.length;

// 与过近过孔相连的 GND 线段一并删除
const killed = [];
for (const b of bad) {
  for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
    const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
    if (!l || l.net !== 'GND') continue;
    const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
    if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
    const near1 = Math.hypot(x1 - b.x, y1 - b.y) < 3, near2 = Math.hypot(x2 - b.x, y2 - b.y) < 3;
    const shortSeg = Math.hypot(x2 - x1, y2 - y1) < 30;
    if ((near1 || near2) && shortSeg) { await eda.pcb_PrimitiveLine.delete(id); killed.push({ seg: [[x1, y1], [x2, y2]], who: b.worst }); }
  }
  await eda.pcb_PrimitiveVia.delete(b.id);
}
log.killed = killed;

await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.ratErr = String(e); }
await new Promise((r) => setTimeout(r, 4000));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3500));
const p1 = await eda.pcb_Drc.check(true, false, false);
await new Promise((r) => setTimeout(r, 1500));
const p2 = await eda.pcb_Drc.check(true, false, false);
const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
const rl = await eda.pcb_Document.getRatlines().catch(() => []);
return { log, p1, p2, vioCount: vios.length, vios, ratlines: Array.isArray(rl) ? rl.length : -1 };
