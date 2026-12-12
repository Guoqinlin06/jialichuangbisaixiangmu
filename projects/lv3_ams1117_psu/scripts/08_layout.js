// Lv.3 PCB 布局 v2：排针竖放，让 VIN_5V / 3V3 走线不跨 GND 焊盘
const S = 39.3701;
const W = Math.round(25 * S), H = Math.round(20 * S);
const layout = {
  J1: [2.5, 7.0, 90],   // 5V 输入，竖放：pin1(VIN_5V) 朝上
  D1: [9.0, 7.0, 180],  // SS34：A(阳极)朝左接 5V，K(阴极)朝右接 VIN
  C1: [11.0, 13.0, 0],  // 输入 10uF
  U1: [16.0, 7.0, 180], // AMS1117：散热片(tab=3V3)朝右
  C2: [19.5, 13.0, 0],  // 输出 22uF
  J2: [22.5, 7.0, 90],  // 3.3V 输出，竖放：pin1(3V3) 朝上
  R1: [18.5, 17.0, 0],  // 指示灯限流
  D2: [22.0, 17.0, 180],// LED：A 朝左接限流电阻
};
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const idByRef = {};
for (const c of comps) { try { idByRef[c.getState_Designator()] = c.getState_PrimitiveId(); } catch (e) {} }
const moved = [], missing = [];
for (const [ref, [xmm, ymm, rot]] of Object.entries(layout)) {
  const id = idByRef[ref];
  if (!id) { missing.push(ref); continue; }
  try {
    await eda.pcb_PrimitiveComponent.modify(id, { x: Math.round(xmm * S), y: Math.round(ymm * S), rotation: rot });
    moved.push({ ref, x: Math.round(xmm * S), y: Math.round(ymm * S), rot });
  } catch (e) { missing.push(ref + ':' + String(e).slice(0, 60)); }
}
await new Promise((r) => setTimeout(r, 1000));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
const comps2 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const pads = [];
for (const c of comps2) {
  const des = c.getState_Designator?.() || '?';
  const ps = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  pads.push({
    des, x: c.getState_X?.(), y: c.getState_Y?.(), rot: c.getState_Rotation?.(),
    pads: (ps || []).map((p) => ({ num: p.padNumber, net: p.net, x: p.x, y: p.y })),
  });
}
return { board: [25, 20], W, H, moved, missing, pads };
