// 收尾修复：
//  1) J1 的 A1B12 / B1A12 恢复原宽并各外移 3mil（远离外壳槽区，压进 0.152mm 规则）
//  2) 自动布线遗留的悬空 GND 线头补地过孔（同时增加地缝合）
//  3) 重建铺铜 + 刷新网络表 + DRC
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const log = {};

// ---- 1) 焊盘恢复 + 外移 ----
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padInfo = [];
for (const c of comps) {
  const ref = c.getState_Designator();
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    padInfo.push({ ref, num: String(q.padNumber), net: q.net || '', x: +q.x, y: +q.y, hw: 0, hh: 0, pad: q.pad, id: q.primitiveId, hole: q.hole, layer: q.layer, rot: c.getState_Rotation?.() || 0 });
  }
}
log.padMoves = [];
for (const p of padInfo) {
  if (p.ref !== 'J1') continue;
  if (p.num !== 'A1B12' && p.num !== 'B1A12') continue;
  const dy = p.num === 'B1A12' ? 3 : -3;
  let r1 = false, r2 = false;
  try { r1 = !!(await eda.pcb_PrimitivePad.modify(p.id, { pad: ['RECT', 11.8, 45.3, 0] })); } catch (e) { r1 = String(e); }
  try { r2 = !!(await eda.pcb_PrimitivePad.modify(p.id, { x: p.x, y: p.y + dy })); } catch (e) { r2 = String(e); }
  log.padMoves.push({ num: p.num, from: [p.x, p.y], to: [p.x, p.y + dy], shape: r1, move: r2 });
}
await new Promise((r) => setTimeout(r, 400));

// ---- 2) GND 悬空线头补过孔 ----
function padHit(x, y, onlyNet) {
  for (const p of padInfo) {
    if (onlyNet && p.net !== onlyNet) continue;
    const hw = (p.pad && p.pad[2] ? p.pad[1] : 0), hh = (p.pad && p.pad[2] ? p.pad[2] : 0);
    const rot = (((p.rot % 180) + 180) % 180);
    const ax = rot === 90 ? hh / 2 : hw / 2, ay = rot === 90 ? hw / 2 : hh / 2;
    if (Math.abs(x - p.x) <= ax + 2 && Math.abs(y - p.y) <= ay + 2) return true;
  }
  return false;
}
const viasAll = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v) viasAll.push({ net: v.net, x: +v.x, y: +v.y, id });
}
let stitched = 0, stitchFail = 0;
const ends = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || l.net !== 'GND') continue;
  const a=[+l.x1, +l.y1], b=[+l.x2, +l.y2];
  if (!a.every(Number.isFinite) || !b.every(Number.isFinite)) continue;
  ends.push(a, b);
}
const seen = new Set();
for (const [x, y] of ends) {
  const k = x.toFixed(0) + ',' + y.toFixed(0);
  if (seen.has(k)) continue;
  seen.add(k);
  if (padHit(x, y, 'GND')) continue;
  const hasVia = viasAll.some((v) => v.net === 'GND' && Math.hypot(v.x - x, v.y - y) < 18);
  if (hasVia) continue;
  // 该点是否被其它网络的铜皮占住
  let blocked = false;
  for (const p of padInfo) {
    if (p.net === 'GND') continue;
    const rot = (((p.rot % 180) + 180) % 180);
    const ax = rot === 90 ? (p.pad[2] || 0) / 2 : (p.pad[1] || 0) / 2;
    const ay = rot === 90 ? (p.pad[1] || 0) / 2 : (p.pad[2] || 0) / 2;
    const dx = Math.max(0, Math.abs(x - p.x) - ax), dy = Math.max(0, Math.abs(y - p.y) - ay);
    if (Math.hypot(dx, dy) < 18) { blocked = true; break; }
  }
  if (blocked || x < 45 || x > 1375 || y < 45 || y > 705) { stitchFail++; continue; }
  const ok = await eda.pcb_PrimitiveVia.create('GND', x, y, 12, 24);
  if (ok) { stitched++; viasAll.push({ net: 'GND', x, y }); } else stitchFail++;
}
log.stitch = { stitched, stitchFail, ends: ends.length };

// ---- 3) 重建 + 复核 ----
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.ratErr = String(e); }
await new Promise((r) => setTimeout(r, 4000));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3000));
const passed = await eda.pcb_Drc.check(true, false, false);
let vios = [];
if (!passed) {
  const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
  vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
}
return { log, passed, vioCount: vios.length, vios };
