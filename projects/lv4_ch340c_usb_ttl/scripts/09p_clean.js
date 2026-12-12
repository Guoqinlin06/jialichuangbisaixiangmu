// 收尾：清掉两个残留 No Connection（重放这两段线）+ 两个加宽地焊盘长度微调（DFM 修边）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const log = {};
// 1) 读两条问题线段
const targets = ['c5208c469ea3db87', 'eec803f7aa463826'];
log.read = [];
const redo = [];
for (const id of targets) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch((e) => null);
  log.read.push(l ? { keys: Object.keys(l), net: l.net, L: l.layer, x1: l.x1, y1: l.y1, x2: l.x2, y2: l.y2, w: l.lineWidth } : 'null');
  if (l && Number.isFinite(+l.x1)) redo.push({ net: l.net, L: l.layer, x1: +l.x1, y1: +l.y1, x2: +l.x2, y2: +l.y2, w: l.lineWidth });
}
if (redo.length === 2) {
  for (const id of targets) await eda.pcb_PrimitiveLine.delete(id);
  await new Promise((r) => setTimeout(r, 300));
  for (const r of redo) await eda.pcb_PrimitiveLine.create(r.net, r.L, r.x1, r.y1, r.x2, r.y2, r.w, false);
  log.redone = redo.length;
}
// 2) J1 两个加宽地焊盘：长度 45.3 → 40（每侧修边 2.65mil，增大与外壳槽区间距）
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
log.pad = [];
for (const c of comps) {
  if (c.getState_Designator() !== 'J1') continue;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const n = String(q.padNumber);
    if (n !== 'A1B12' && n !== 'B1A12') continue;
    const sh = q.pad || [];
    const ok = await eda.pcb_PrimitivePad.modify(q.primitiveId, { pad: ['RECT', sh[1], 40, 0] }).catch(() => false);
    log.pad.push({ n, from: sh, ok: !!ok });
  }
}
await new Promise((r) => setTimeout(r, 500));
// 3) 重建并复核
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.ratErr = String(e); }
await new Promise((r) => setTimeout(r, 4000));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3500));
const p1 = await eda.pcb_Drc.check(true, false, false);
await new Promise((r) => setTimeout(r, 1200));
const p2 = await eda.pcb_Drc.check(true, false, false);
const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
const rl = await eda.pcb_Document.getRatlines().catch(() => []);
return { log, p1, p2, vioCount: vios.length, vios, ratlines: Array.isArray(rl) ? rl.length : (rl && rl.value ? rl.value.length : -1) };
