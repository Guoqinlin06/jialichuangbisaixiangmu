// 修正版：清掉 USB_DP 底层全部线段，重建「竖段 + 等长 zigzag 水平段」
// 上一版把点数组写成扁平 [x,y] 序列时首点错位，导致长度暴增与短线自碰
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const log = { steps: [] };
const BOTL = 2, W = 10;

// ---------- 1. 删除 DP 在底层的全部线段 ----------
const del = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || l.net !== 'USB_DP' || +l.layer !== BOTL) continue;
  const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
  if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
  await eda.pcb_PrimitiveLine.delete(id);
  del.push([[x1, y1], [x2, y2]]);
}
log.deleted = del;

// ---------- 2. 重建折线：竖段 + 水平 zigzag ----------
// 竖段：过孔(620,336.6) → 拐点(620,212)
// 水平段：(620,212) → (655,212) → 8 段 zigzag（幅度 20mil / 步距 12mil）→ (751,212) → (805,212)
const PTS = [[620, 336.6], [620, 212], [655, 212]];
const amp = 20, step = 12, n = 8, y0 = 212;
for (let i = 0; i < n; i++) {
  PTS.push([655 + (i + 1) * step, (i % 2 === 0) ? y0 + amp : y0]);
}
PTS.push([805, 212]);

const clean = [];
for (const q of PTS) {
  const last = clean[clean.length - 1];
  if (!last || Math.hypot(last[0] - q[0], last[1] - q[1]) > 0.01) clean.push(q);
}
let total = 0;
for (let i = 0; i + 1 < clean.length; i++) {
  const a = clean[i], b = clean[i + 1];
  await eda.pcb_PrimitiveLine.create('USB_DP', BOTL, a[0], a[1], b[0], b[1], W, false);
  total += Math.hypot(b[0] - a[0], b[1] - a[1]);
}
log.path = clean;
log.bottomLen_mil = +total.toFixed(1);

// ---------- 3. 重建铺铜 + 保存 ----------
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.ratErr = String(e); }
await new Promise((r) => setTimeout(r, 2500));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3000));

// ---------- 4. 回读长度 ----------
const len = { USB_DP: 0, USB_DN: 0 };
const cnt = { USB_DP: 0, USB_DN: 0 };
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || !(l.net in len)) continue;
  const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
  if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
  len[l.net] += Math.hypot(x2 - x1, y2 - y1); cnt[l.net]++;
}
log.len_mil = { DP: +len.USB_DP.toFixed(1), DN: +len.USB_DN.toFixed(1), DPsegs: cnt.USB_DP, DNsegs: cnt.USB_DN };
log.skew_mil = +Math.abs(len.USB_DP - len.USB_DN).toFixed(1);
log.len_mm = { DP: +(len.USB_DP * 0.0254).toFixed(2), DN: +(len.USB_DN * 0.0254).toFixed(2) };
log.skew_mm = +(Math.abs(len.USB_DP - len.USB_DN) * 0.0254).toFixed(3);

const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
const rl = await eda.pcb_Document.getRatlines().catch(() => []);
return { log, vioCount: vios.length, vios, ratlines: Array.isArray(rl) ? rl.length : -1 };
