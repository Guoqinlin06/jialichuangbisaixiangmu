// 布局第二轮修正：按实际焊盘尺寸重排底部功能区，避免焊盘相撞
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

const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c.getState_PrimitiveId();

const T = {
  R1:  [279.5, 105, 0],
  R2:  [429.1, 105, 0],
  R3:  [655, 175, 270],
  R4:  [705, 175, 270],
  D2:  [780, 105, 0],
  D3:  [900, 105, 0],
  C3:  [830, 175, 0],
  JP2: [1080, 110, 0],
  C4:  [565, 600, 0],
};
const moved = {};
for (const [ref, [x, y, rot]] of Object.entries(T)) {
  const pid = byRef[ref];
  if (!pid) { moved[ref] = 'MISSING'; continue; }
  moved[ref] = !!(await eda.pcb_PrimitiveComponent.modify(pid, { x, y, rotation: rot }));
}
await new Promise((r) => setTimeout(r, 800));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1200));

// 导出全部焊盘（含尺寸/层/孔），供间距自检
const comps2 = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const out = [];
for (const c of comps2) {
  const ref = c.getState_Designator();
  const rot = c.getState_Rotation?.() || 0;
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    out.push({ ref, rot, num: q.padNumber, net: q.net || '', x: +(+q.x).toFixed(2), y: +(+q.y).toFixed(2), pad: q.pad, hole: q.hole, layer: q.layer });
  }
}
return { moved, pads: out };
