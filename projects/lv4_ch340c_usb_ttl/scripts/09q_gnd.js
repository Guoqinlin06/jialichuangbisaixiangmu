// 用正确字段（startX/startY/endX/endY）处理两段残留 GND 线：重放 + 松脱端补地过孔
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const log = {};
// 焊盘几何
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padsAll = [];
for (const c of comps) {
  const ref = c.getState_Designator();
  const rot = ((((c.getState_Rotation?.() || 0) % 180) + 180) % 180);
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const sh = q.pad || []; const a = sh[1] || 0, b = sh[2] != null ? sh[2] : a;
    const ax = rot === 90 ? b / 2 : a / 2, ay = rot === 90 ? a / 2 : b / 2;
    padsAll.push({ ref, num: String(q.padNumber), net: q.net || '', x: +q.x, y: +q.y, ax, ay });
  }
}
const onPad = (x, y) => padsAll.some((p) => Math.abs(x - p.x) <= p.ax + 3 && Math.abs(y - p.y) <= p.ay + 3);
const viasNow = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v) viasNow.push({ net: v.net, x: +v.x, y: +v.y });
}
const hasVia = (x, y) => viasNow.some((v) => v.net === 'GND' && Math.hypot(v.x - x, v.y - y) < 20);

// 两条问题线
const lines = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || l.net !== 'GND') continue;
  const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
  if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
  lines.push({ id, x1, y1, x2, y2, w: l.lineWidth, L: l.layer, mid: [(x1 + x2) / 2, (y1 + y2) / 2] });
}
log.gndLines = lines.length;
log.suspect = lines.filter((l) => Math.abs(l.mid[1] - 630.5) < 3).map((l) => ({ p: [[l.x1, l.y1], [l.x2, l.y2]], w: l.w, L: l.L }));

let recreated = 0, newVias = 0, skipped = 0;
for (const l of lines) {
  if (Math.abs(l.mid[1] - 630.5) > 3) continue;          // 只处理这两段
  const ends = [[l.x1, l.y1], [l.x2, l.y2]];
  await eda.pcb_PrimitiveLine.delete(l.id);
  const ok = await eda.pcb_PrimitiveLine.create('GND', l.L, l.x1, l.y1, l.x2, l.y2, l.w, false);
  if (ok) recreated++;
  for (const [x, y] of ends) {
    if (onPad(x, y) || hasVia(x, y)) continue;
    if (x < 45 || x > 1375 || y < 45 || y > 705) { skipped++; continue; }
    const v = await eda.pcb_PrimitiveVia.create('GND', x, y, 12, 24);
    if (v) { newVias++; viasNow.push({ net: 'GND', x, y }); } else skipped++;
  }
}
log.result = { recreated, newVias, skipped };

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
return { log, p1, p2, vioCount: vios.length, vios };
