// Lv.4 布局优化：把去耦电容移到对应引脚旁、J2 掉头（pin1 GND 朝下）、JP1 左移让出右侧走线道
// 目的：消除长距离跨板网络（V3/VCC/VBUS），让布线拓扑不产生同层交叉
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}

// 清掉旧布线，布局改动后重新走
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveLine.delete(id);
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveVia.delete(id);
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitivePour.delete(id);

const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c.getState_PrimitiveId();

// 新的位置/旋转（mil）
const T = {
  R3:  [655, 190, 270],   // TXD 限流电阻，竖放，TXD 端朝上
  R4:  [705, 120, 270],   // RXD 限流电阻
  D2:  [740, 160, 0],     // 红灯：LED_TX 在左
  D3:  [790, 120, 0],     // 绿灯：LED_RX 在左
  C3:  [830, 180, 0],     // V3 100nF，紧贴 U1.4
  JP2: [960, 200, 0],     // V3-VCC 跳线，靠近指示灯区
  C1:  [420, 600, 0],     // VBUS 10uF
  C4:  [545, 600, 0],     // VCC 100nF，紧贴 U1.16
  JP1: [1082, 641.7, 0],  // 5V/3V3 选择，左移 40mil 让出右侧通道
  J2:  [1311, 374, 90],   // 6P 排针掉头：1=GND 在下，6=VBUS 在上
};
const moved = {};
for (const [ref, [x, y, rot]] of Object.entries(T)) {
  const pid = byRef[ref];
  if (!pid) { moved[ref] = 'MISSING'; continue; }
  const r = await eda.pcb_PrimitiveComponent.modify(pid, { x, y, rotation: rot });
  moved[ref] = !!r;
}
await new Promise((r) => setTimeout(r, 800));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1200));

// 回读全部焊盘坐标
const comps2 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const pads = {};
for (const c of comps2) {
  const ref = c.getState_Designator();
  const cid = c.getState_PrimitiveId();
  pads[ref] = ((await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid)) || [])
    .map((q) => ({ n: q.padNumber, net: q.net, x: +(+q.x).toFixed(1), y: +(+q.y).toFixed(1), pad: q.pad, hole: q.hole }))
    .sort((a, b) => String(a.n).localeCompare(String(b.n), undefined, { numeric: true }));
  pads[ref].rot = c.getState_Rotation?.();
}
return { moved, pads };
