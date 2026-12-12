// USB 差分对等长调节：在 USB_DP 底层水平段插入 zigzag 补偿线
// 目标：|L(DP) - L(DN)| < 0.2mm（全速 USB 远超裕量）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const log = { steps: [] };
const TOPL = 1, BOTL = 2;
const NEAR = (a, b, t) => Math.abs(a - b) <= t;

// ---------- 1. 找并删除 DP 底层 y=212 水平段 ----------
const del = [];
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || l.net !== 'USB_DP') continue;
  const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
  if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
  if (+l.layer === BOTL && NEAR(y1, 212, 1.5) && NEAR(y2, 212, 1.5) && Math.abs(x2 - x1) > 100) {
    await eda.pcb_PrimitiveLine.delete(id);
    del.push({ id, seg: [[x1, y1], [x2, y2]] });
  }
}
log.deleted = del;

// ---------- 2. 重放为 zigzag（幅度 20mil，步距 12mil，8 段 ≈ +90.4mil） ----------
const W = 10;
const y0 = 212;
const xs = [620, 655];
const amp = 20, step = 12, n = 8;
for (let i = 0; i < n; i++) {
  const xa = 655 + i * step, xb = 655 + (i + 1) * step;
  const ya = (i % 2 === 0) ? y0 : y0 + amp;
  const yb = (i % 2 === 0) ? y0 + amp : y0;
  xs.push(xa, ya);
}
xs.push(751, y0, 805, y0);
// 拼成折线后分段创建
const pts = [];
for (let i = 0; i + 1 < xs.length; i += 2) pts.push([xs[i], xs[i + 1]]);
// 去重相邻重复点
const clean = [];
for (const q of pts) {
  const last = clean[clean.length - 1];
  if (!last || Math.hypot(last[0] - q[0], last[1] - q[1]) > 0.01) clean.push(q);
}
log.points = clean;
const made = [];
for (let i = 0; i + 1 < clean.length; i++) {
  const a = clean[i], b = clean[i + 1];
  const net = 'USB_DP', layer = BOTL;
  await eda.pcb_PrimitiveLine.create(net, layer, a[0], a[1], b[0], b[1], W, false);
  made.push([a, b]);
}
log.created = made.length;

// ---------- 3. 重建铺铜 + 保存 + DRC ----------
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
try { await eda.pcb_Document.startCalculatingRatline(); } catch (e) { log.ratErr = String(e); }
await new Promise((r) => setTimeout(r, 2500));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 3000));

// ---------- 4. 回读长度 ----------
const len = { USB_DP: 0, USB_DN: 0 };
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId()) || []) {
  const l = await eda.pcb_PrimitiveLine.get(id).catch(() => null);
  if (!l || !(l.net in len)) continue;
  const x1 = +l.startX, y1 = +l.startY, x2 = +l.endX, y2 = +l.endY;
  if (![x1, y1, x2, y2].every(Number.isFinite)) continue;
  len[l.net] += Math.hypot(x2 - x1, y2 - y1);
}
log.len_mil = { DP: +len.USB_DP.toFixed(1), DN: +len.USB_DN.toFixed(1) };
log.skew_mil = +Math.abs(len.USB_DP - len.USB_DN).toFixed(1);
log.len_mm = { DP: +(len.USB_DP * 0.0254).toFixed(2), DN: +(len.USB_DN * 0.0254).toFixed(2) };
log.skew_mm = +(Math.abs(len.USB_DP - len.USB_DN) * 0.0254).toFixed(3);

const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
const rl = await eda.pcb_Document.getRatlines().catch(() => []);
return { log, vioCount: vios.length, vios, ratlines: Array.isArray(rl) ? rl.length : -1 };
