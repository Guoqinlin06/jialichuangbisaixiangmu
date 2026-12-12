const TOP = 1, BOTTOM = 2, VIA_HOLE = 12, VIA_D = 24;
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}

// ---- 删掉 USB 差分对旧走线，按修正后的几何重放 ----
const kill = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (l && (l.net === 'USB_DP' || l.net === 'USB_DN')) kill.push(id);
}
for (const id of kill) await eda.pcb_PrimitiveLine.delete(id);
const kv = [];
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []) {
  const v = await eda.pcb_PrimitiveVia.get(id).catch(() => null);
  if (v && (v.net === 'USB_DP' || v.net === 'USB_DN')) kv.push(id);
}
for (const id of kv) await eda.pcb_PrimitiveVia.delete(id);
await new Promise((r) => setTimeout(r, 400));

let nSeg = 0;
async function seg(net, L, x1, y1, x2, y2, w) { if (await eda.pcb_PrimitiveLine.create(net, L, x1, y1, x2, y2, w, false)) nSeg++; }
async function via(net, x, y) { return !!(await eda.pcb_PrimitiveVia.create(net, x, y, VIA_HOLE, VIA_D)); }
async function poly(net, L, w, pts) { for (let i = 0; i + 1 < pts.length; i++) await seg(net, L, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w); }

// DP：A6 抬升段改 8mil、y=387，避开 B7 焊盘（USB_DN）
await poly('USB_DP', TOP, 10, [[312.6, 383.8], [330, 383.8]]);
await poly('USB_DP', TOP, 8, [[330, 383.8], [330, 387], [405, 387], [405, 336.6]]);
await poly('USB_DP', TOP, 10, [[312.6, 344.5], [352, 344.5], [352, 336.6], [485.8, 336.6]]);
await poly('USB_DP', TOP, 10, [[405, 336.6], [485.8, 336.6]]);
await poly('USB_DP', TOP, 10, [[485.8, 336.6], [576.2, 336.6], [620, 336.6]]);
await poly('USB_DP', BOTTOM, 10, [[620, 336.6], [620, 212], [805, 212]]);
await poly('USB_DP', TOP, 10, [[805, 212], [805, 266.9]]);
await via('USB_DP', 620, 336.6);
await via('USB_DP', 805, 212);

await poly('USB_DN', TOP, 10, [[312.6, 403.5], [440, 403.5], [440, 411.4]]);
await poly('USB_DN', TOP, 10, [[312.6, 364.2], [376, 364.2]]);
await poly('USB_DN', BOTTOM, 10, [[376, 364.2], [376, 411.4], [440, 411.4]]);
await poly('USB_DN', TOP, 10, [[440, 411.4], [485.8, 411.4], [576.2, 411.4]]);
await poly('USB_DN', TOP, 10, [[576.2, 411.4], [880, 411.4], [880, 266.9], [855, 266.9]]);
await via('USB_DN', 376, 364.2);
await via('USB_DN', 440, 411.4);

// ---- 尝试微调 J1 两个加宽地焊盘宽度（消除与外壳槽区的 1mil 差） ----
const padFix = [];
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
for (const c of comps) {
  if (c.getState_Designator() !== 'J1') continue;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    if (String(q.padNumber) !== 'A1B12' && String(q.padNumber) !== 'B1A12') continue;
    const sh = q.pad || [];
    try {
      const r = await eda.pcb_PrimitivePad.modify(q.primitiveId, { pad: [sh[0], 20, sh[2]] });
      padFix.push({ num: q.padNumber, from: sh, ok: !!r });
    } catch (e) { padFix.push({ num: q.padNumber, from: sh, ok: false, err: String(e) }); }
  }
}
await new Promise((r) => setTimeout(r, 500));

// ---- 重建铺铜并复检 ----
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 2500));

const passed = await eda.pcb_Drc.check(true, false, false);
let vios = [];
if (!passed) {
  const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
  vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance }));
}
// 差分对长度（mil）
let lenDP = 0, lenDN = 0;
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l) continue;
  const d = Math.hypot(l.x2 - l.x1, l.y2 - l.y1);
  if (l.net === 'USB_DP') lenDP += d;
  if (l.net === 'USB_DN') lenDN += d;
}
return { nSeg, padFix, passed, vioCount: vios.length, vios, lenDP: +lenDP.toFixed(1), lenDN: +lenDN.toFixed(1) };
