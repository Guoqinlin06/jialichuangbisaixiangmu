// 最终复核：铺铜改为删孤岛、J1 加宽地焊盘再收窄、刷新未布线网络表后跑 DRC
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const log = [];

// 1) 重建铺铜（不保留孤岛）
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitivePour.delete(id);
const poly = eda.pcb_MathPolygon.createPolygon([20, 20, 'L', 1398, 20, 1398, 729, 20, 729, 20, 20]);
const pour = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'GND_BOTTOM', 1, 8, false);
log.push({ pour: !!pour });

// 2) J1 加宽地焊盘收窄到 18mil（消除与外壳槽区 1mil 差距）
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padsBefore = [];
for (const c of comps) {
  if (c.getState_Designator() !== 'J1') continue;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const n = String(q.padNumber);
    if (n !== 'A1B12' && n !== 'B1A12') continue;
    padsBefore.push({ num: n, before: q.pad });
    try {
      await eda.pcb_PrimitivePad.modify(q.primitiveId, { pad: [q.pad[0], 18, q.pad[2], q.pad[3] || 0] });
    } catch (e) { log.push({ padErr: String(e) }); }
  }
}
await new Promise((r) => setTimeout(r, 400));
const comps2 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const padsAfter = [];
for (const c of comps2) {
  if (c.getState_Designator() !== 'J1') continue;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const n = String(q.padNumber);
    if (n === 'A1B12' || n === 'B1A12') padsAfter.push({ num: n, after: q.pad, x: q.x, y: q.y });
  }
}
log.push({ padsBefore, padsAfter });

// 3) 重建铜区 + 刷新未布线网络表
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.push({ ratErr: String(e) }); }
let st = null;
for (let i = 0; i < 40; i++) {
  st = await eda.pcb_Document.getCalculatingRatlineStatus().catch(() => null);
  if (!st || st === 0 || st === false) break;
  await new Promise((r) => setTimeout(r, 500));
}
log.push({ ratStatus: st });
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3000));

const passed = await eda.pcb_Drc.check(true, false, false);
let vios = [];
if (!passed) {
  const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
  vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance }));
}
return { log, passed, vioCount: vios.length, vios };
