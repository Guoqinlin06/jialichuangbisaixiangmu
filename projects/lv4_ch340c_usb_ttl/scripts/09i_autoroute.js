// 方案调整：USB 差分对手工定线，其余网络交给 EDA 内置自动布线器；最后重建铺铜
const TOP = 1, BOTTOM = 2, VIA_HOLE = 12, VIA_D = 24;
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveLine.delete(id);
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveVia.delete(id);
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitivePour.delete(id);
await new Promise((r) => setTimeout(r, 600));

let cfg = null, srcs = null;
try { cfg = await eda.pcb_Document.getAutoRoutingUserConfig(); } catch (e) { cfg = 'ERR ' + String(e); }
try { srcs = eda.pcb_Document.getAutoRouteBoardSources(); if (srcs && typeof srcs.then === 'function') srcs = await srcs; } catch (e) { srcs = 'ERR ' + String(e); }
srcs = JSON.stringify(srcs).slice(0, 200);

// ---- USB 差分对手工定线 ----
let nSeg = 0;
async function seg(net, L, x1, y1, x2, y2, w) { if (await eda.pcb_PrimitiveLine.create(net, L, x1, y1, x2, y2, w, false)) nSeg++; }
async function via(net, x, y) { return !!(await eda.pcb_PrimitiveVia.create(net, x, y, VIA_HOLE, VIA_D)); }
const W = 10;
const dp = [
  [TOP, [[312.6, 383.8], [330, 383.8], [330, 388], [405, 388], [405, 336.6]]],
  [TOP, [[312.6, 344.5], [352, 344.5], [352, 336.6], [485.8, 336.6]]],
  [TOP, [[405, 336.6], [485.8, 336.6]]],
  [TOP, [[485.8, 336.6], [576.2, 336.6]]],
  [TOP, [[576.2, 336.6], [620, 336.6]]],
  [BOTTOM, [[620, 336.6], [620, 212], [805, 212]]],
  [TOP, [[805, 212], [805, 266.9]]],
];
const dn = [
  [TOP, [[312.6, 403.5], [440, 403.5], [440, 411.4]]],
  [TOP, [[312.6, 364.2], [376, 364.2]]],
  [BOTTOM, [[376, 364.2], [376, 411.4], [440, 411.4]]],
  [TOP, [[440, 411.4], [485.8, 411.4]]],
  [TOP, [[485.8, 411.4], [576.2, 411.4]]],
  [TOP, [[576.2, 411.4], [880, 411.4], [880, 266.9], [855, 266.9]]],
];
for (const [L, pts] of dp) for (let i = 0; i + 1 < pts.length; i++) await seg('USB_DP', L, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], W);
for (const [L, pts] of dn) for (let i = 0; i + 1 < pts.length; i++) await seg('USB_DN', L, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], W);
await via('USB_DP', 620, 336.6);
await via('USB_DP', 805, 212);
await via('USB_DN', 376, 364.2);
await via('USB_DN', 440, 411.4);
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));

// ---- 内置自动布线 ----
let auto = null;
try {
  const t0 = Date.now();
  auto = await eda.pcb_Document.autoRouting();
  auto = { ok: true, ret: auto, ms: Date.now() - t0 };
} catch (e) { auto = { ok: false, err: String(e) }; }
await new Promise((r) => setTimeout(r, 1500));
await eda.pcb_Document.save();

// ---- 铺铜 + 重建铜区 ----
const pourPoly = eda.pcb_MathPolygon.createPolygon([20, 20, 'L', 1398, 20, 1398, 729, 20, 729, 20, 20]);
await eda.pcb_PrimitivePour.create('GND', BOTTOM, pourPoly, 'solid', true, 'GND_BOTTOM', 1, 8, false);
const rb = await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch((e) => 'ERR ' + String(e));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 2500));

const lines = ((await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []).length;
const vias = ((await eda.pcb_PrimitiveVia.getAllPrimitiveId()) || []).length;
const passed = await eda.pcb_Drc.check(true, false, false);
let vios = [];
if (!passed) {
  const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
  vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position, min: v.minDistance }));
}
const byType = {};
for (const v of vios) { const k = (v.type || '') + '/' + (v.o1 || '') + '-' + (v.o2 || ''); byType[k] = (byType[k] || 0) + 1; }
return { cfg, auto, nSeg, lines, vias, rebuild: String(rb).slice(0, 120), passed, vioCount: vios.length, byType, vios: vios.slice(0, 20) };
