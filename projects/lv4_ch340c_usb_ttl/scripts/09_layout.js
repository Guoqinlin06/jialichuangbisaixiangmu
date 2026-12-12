// Lv.4 布局 v1 + 板框（2 层，35×18mm）
// 差分对方向推导（关键）：
//   J1 rot270 后信号脚竖排在 x=锚点+92.6；DP 脚 A6/B6 在 y=384.8/345.4，DN 脚 A7/B7 在 y=365.1/404.5 —— 交错。
//   D1 rot90 后左侧为 pin4(DN,上) / pin5(VBUS,中) / pin6(DP,下)，正好「DN 上、DP 下」，
//   与 Type-C 的「DN 在上、DP 在下」一致，D+/D- 从接口到 ESD 全程不交叉。
const S = 39.3701;
const W = Math.round(35 * S), H = Math.round(18 * S); // 1378 x 709 mil
const TOP = 1, BOTTOM = 2, OUTLINE = 11;

{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}

// ---- 布局（mm）----
const layout = {
  J1: [5.6, 9.5, 270],   // Type-C 母座，开口朝板左边缘
  D1: [13.5, 9.5, 90],   // ESD 紧贴接口（与接口留 168mil 走线区给 D+/D- 换层）
  U1: [19.8, 9.65, 0],   // CH340C
  C1: [13.0, 14.5, 0],   // VBUS 10uF
  C4: [10.0, 14.5, 90],  // VCC 100nF（竖放，贴近 U1.VCC）
  U2: [17.5, 16.3, 0],   // 3.3V LDO
  C2: [20.5, 16.3, 90],  // 3V3 10uF
  JP1: [28.5, 16.3, 0],  // VCC 电平选择 3P
  JP2: [28.5, 13.85, 0], // V3 联动选择 2P
  J2: [33.3, 9.5, 270],  // 6P 输出排针，沿板右边缘
  R1: [7.1, 3.0, 0],     // CC1 5.1k
  R2: [10.9, 3.0, 0],    // CC2 5.1k
  C3: [14.7, 3.0, 0],    // V3 100nF
  R3: [19.3, 3.0, 0],    // TX 限流
  D2: [22.4, 3.0, 0],    // TX 指示（红）
  R4: [19.3, 5.3, 0],    // RX 限流
  D3: [22.4, 5.3, 0],    // RX 指示（绿）
};
const comps0 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const idByRef = {};
for (const c of comps0) { try { idByRef[c.getState_Designator()] = c.getState_PrimitiveId(); } catch (e) {} }
const movedFail = [];
for (const [ref, [xmm, ymm, rot]] of Object.entries(layout)) {
  if (!idByRef[ref]) { movedFail.push({ ref, err: 'not found' }); continue; }
  await eda.pcb_PrimitiveComponent.modify(idByRef[ref], { x: Math.round(xmm * S), y: Math.round(ymm * S), rotation: rot });
}
await new Promise((r) => setTimeout(r, 900));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 600));

// ---- 板框 ----
for (const id of (await eda.pcb_PrimitivePolyline.getAllPrimitiveId().catch(() => [])) || []) {
  await eda.pcb_PrimitivePolyline.delete(id);
}
const boardPoly = eda.pcb_MathPolygon.createPolygon([20, 20, 'L', W + 20, 20, W + 20, H + 20, 20, H + 20, 20, 20]);
await eda.pcb_PrimitivePolyline.create('', OUTLINE, boardPoly, 0.1, false);
await new Promise((r) => setTimeout(r, 600));

// ---- 读焊盘 ----
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const P = {};
for (const c of comps) {
  const des = c.getState_Designator();
  const ps = (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || [];
  for (const p of ps) P[des + '.' + p.padNumber] = { x: p.x, y: p.y, net: p.net || '', pad: p.pad, hole: p.hole, layer: p.layer };
}
const brief = {};
for (const [k, v] of Object.entries(P)) (brief[k.split('.')[0]] = brief[k.split('.')[0]] || []).push(`${k.split('.')[1]}:${(v.net || '-')}(${v.x.toFixed(1)},${v.y.toFixed(1)})`);
const out = {};
for (const k of Object.keys(brief).sort()) out[k] = brief[k].join(' ');
return { W, H, movedFail, pins: out };
