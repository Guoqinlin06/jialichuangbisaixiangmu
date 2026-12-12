// Lv.3 布局修正 v3 + 布线 + 铺铜
// 修正点：
//  1) D1 右移不足，D1.pad1(VIN) 与 U1.pad2(3V3) 焊盘重叠 16mil → D1 左移到 8.0mm
//  2) VIN 竖线 x=440.6 压到 C1.pad2(GND) → 改走 C1.pad1 焊盘正上方（x=401.6 在 pad1 范围内）
//  3) GND 底层走线经由过孔未连通 → 改用底层整板 GND 铺铜提供回流与连通
const S = 39.3701;
const W = Math.round(25 * S), H = Math.round(20 * S);
const TOP = 1, BOTTOM = 2, OUTLINE = 11;
// 线宽依据 lcv IPC-2152 检查（1oz、ΔT=10°C ≈ 0.02 A/mil）：
//   20mil→0.4A（<0.6A 设计电流，判定瓶颈）
//   40mil→0.8A（≥0.6A，余量 33%）→ 电源线取 40mil(1.0mm)
const PW = 40, SW = 10;

// 确保 PCB 文档处于激活态（其它脚本可能切到了原理图）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
// ---- 1. 布局 ----
const layout = {
  J1: [2.5, 7.0, 90],
  D1: [8.0, 7.0, 180],
  C1: [11.2, 13.0, 0], // pad1 与 D1 阴极同轴，VIN 走线正交
  U1: [16.0, 7.0, 180],
  C2: [19.5, 13.0, 0],
  J2: [22.5, 7.0, 90],
  R1: [18.5, 17.0, 0],
  D2: [22.0, 17.0, 180],
};
const comps0 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const idByRef = {};
for (const c of comps0) { try { idByRef[c.getState_Designator()] = c.getState_PrimitiveId(); } catch (e) {} }
for (const [ref, [xmm, ymm, rot]] of Object.entries(layout)) {
  await eda.pcb_PrimitiveComponent.modify(idByRef[ref], { x: Math.round(xmm * S), y: Math.round(ymm * S), rotation: rot });
}
await new Promise((r) => setTimeout(r, 800));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 600));

// ---- 2. 板框 ----
for (const id of await eda.pcb_PrimitivePolyline.getAllPrimitiveId()) await eda.pcb_PrimitivePolyline.delete(id);
const boardPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', W, 0, W, H, 0, H, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', OUTLINE, boardPoly, 0.1, false);

// ---- 3. 读焊盘 ----
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const P = {};
for (const c of comps) {
  const des = c.getState_Designator();
  const ps = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for (const p of ps) P[des + '.' + p.padNumber] = { x: p.x, y: p.y, net: p.net };
}
const at = (k) => [P[k].x, P[k].y];

// ---- 4. 清理 ----
for (const id of await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) await eda.pcb_PrimitiveLine.delete(id);
for (const id of await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) await eda.pcb_PrimitiveVia.delete(id);
for (const id of await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) await eda.pcb_PrimitivePour.delete(id);

const j1a = at('J1.1'), j1g = at('J1.2');
const d1a = at('D1.2'), d1k = at('D1.1');
const c1v = at('C1.1'), c1g = at('C1.2');
const u1vin = at('U1.3'), u1out = at('U1.2'), u1gnd = at('U1.1'), u1tab = at('U1.4');
const c2o = at('C2.1'), c2g = at('C2.2');
const j2o = at('J2.1'), j2g = at('J2.2');
const r1a = at('R1.1'), r1b = at('R1.2');
const d2a = at('D2.2'), d2k = at('D2.1');

// GND 过孔：放在 SMD 地焊盘外侧
const vC1 = [c1g[0], c1g[1] + 48];
const vU1 = [u1gnd[0], u1gnd[1] + 54];
const vC2 = [c2g[0], c2g[1] + 48];
const vD2 = [d2k[0], d2k[1] + 50];

const routes = [
  // VIN_5V：排针 → SS34 阳极
  ['VIN_5V', TOP, PW, [j1a, [d1a[0], j1a[1]], d1a]],
  // VIN：SS34 阴极 → LDO VIN（向上）；→ 输入电容（向下，x 落在 C1.pad1 范围内）
  ['VIN', TOP, PW, [d1k, [d1k[0], u1vin[1]], u1vin]],
  ['VIN', TOP, PW, [d1k, c1v]],
  // 3V3
  ['3V3', TOP, PW, [u1out, u1tab]],
  ['3V3', TOP, PW, [u1tab, [u1tab[0], j2o[1]], j2o]],
  ['3V3', TOP, PW, [u1tab, [c2o[0], u1tab[1]], c2o]],
  ['3V3', TOP, PW, [c2o, [c2o[0], r1a[1] - 59], [r1a[0], r1a[1] - 59], r1a]],
  // LED_A
  ['LED_A', TOP, SW, [r1b, d2a]],
  // GND 顶层短线 → 过孔（底层地铺铜连通）
  ['GND', TOP, PW, [c1g, vC1]],
  ['GND', TOP, PW, [u1gnd, vU1]],
  ['GND', TOP, PW, [c2g, vC2]],
  ['GND', TOP, PW, [d2k, vD2]],
];

let created = 0;
const errors = [];
for (const [net, layer, width, pts] of routes) {
  for (let k = 0; k + 1 < pts.length; k++) {
    const [x1, y1] = pts[k], [x2, y2] = pts[k + 1];
    if (Math.hypot(x2 - x1, y2 - y1) < 0.5) continue;
    const r = await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false).catch((e) => ({ err: String(e) }));
    if (r && r.getState_PrimitiveId) created++;
    else errors.push({ net, layer, k, r: JSON.stringify(r).slice(0, 150) });
  }
}

// ---- 5. 过孔 ----
const vias = [
  ['GND', vC1], ['GND', vU1], ['GND', vC2], ['GND', vD2],
  ['3V3', [u1tab[0] - 32, u1tab[1] - 16]],
  ['3V3', [u1tab[0] + 32, u1tab[1] - 16]],
  ['3V3', [u1tab[0] - 32, u1tab[1] + 16]],
  ['3V3', [u1tab[0] + 32, u1tab[1] + 16]],
];
let viaCreated = 0;
for (const [net, [x, y]] of vias) {
  const r = await eda.pcb_PrimitiveVia.create(net, x, y, 12, 24).catch((e) => ({ err: String(e) }));
  if (r && r.getState_PrimitiveId) viaCreated++;
  else errors.push({ via: net, x, y, r: JSON.stringify(r).slice(0, 150) });
}

// ---- 6. 铺铜 ----
// 底层整板 GND（内缩 20mil），优先级 1
const gndPoly = eda.pcb_MathPolygon.createPolygon(['R', 20, H - 20, W - 40, H - 40, 0, 0]);
// U1 散热片 3V3 铜皮（顶层 + 底层），优先级 2 高于 GND
const px = u1tab[0] - 57, py = u1tab[1] + 64, pw = 114, ph = 128;
const thPoly = eda.pcb_MathPolygon.createPolygon(['R', px, py, pw, ph, 0, 0]);
let pourCreated = 0;
const pours = [
  ['GND', BOTTOM, gndPoly, 'GND铺铜-底', 1],
  ['3V3', TOP, thPoly, 'U1散热铜皮-顶', 2],
  ['3V3', BOTTOM, thPoly, 'U1散热铜皮-底', 2],
];
for (const [net, layer, poly, name, pri] of pours) {
  const r = await eda.pcb_PrimitivePour.create(net, layer, poly, 'solid', false, name, pri, 10, false).catch((e) => ({ err: String(e) }));
  if (r && r.getState_PrimitiveId) pourCreated++;
  else errors.push({ pour: name, r: JSON.stringify(r).slice(0, 200) });
}
await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => null);
await new Promise((r) => setTimeout(r, 1500));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));

return {
  board: [25, 20], W, H, created, viaCreated, pourCreated, errors,
  pads: Object.fromEntries(Object.entries(P).map(([k, v]) => [k, [Math.round(v.x * 10) / 10, Math.round(v.y * 10) / 10, v.net]])),
};
