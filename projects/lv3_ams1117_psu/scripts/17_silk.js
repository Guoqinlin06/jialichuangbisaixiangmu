// Lv.3 丝印整理：位号统一正放（CENTER 对齐、0° 旋转）并移到无铜区，
// 另加接口功能标注（5V / GND / 3V3 / GND）与板名，便于接线时辨认。
//
// 坐标单位 mil，板框 984×787（25×20mm），Y 向上为正。
// 避让依据（实测焊盘/走线/过孔几何）：
//   顶带 y 100..160 全板无铜（U1.3 焊盘上沿 y=164）
//   J1 焊盘 x 59..137 / y 187..365；J2 焊盘 x 847..925 / y 187..365
//   VIN_5V 走线 y 206..246；3V3 走线 y 206..246；VIN 竖线 x 381..421
//   D1 焊盘 y 237..315；C1/C2 焊盘 y 485..539；R1/D2 焊盘 y 652..686
//   GND 走线 (895.5, 669→719) 占 x 875..915 / y 649..739
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

// ---- 1. 位号重排：[位号, x, y]（CENTER 对齐，0° 旋转） ----
const DES = {
  J1: [98, 130],
  J2: [886, 130],
  U1: [630, 130],
  D1: [315, 360],
  C1: [393, 578],
  C2: [640, 580],
  R1: [702, 725],
  D2: [895, 620],
};
const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const refById = {};
for (const id of compIds) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  refById[id] = c.getState_Designator();
}
const attrIds = (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || [];
const moved = [];
for (const id of attrIds) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a || a.getState_Key() !== 'Designator') continue;
  const ref = refById[a.getState_ParentPrimitiveId()];
  const tgt = DES[ref];
  if (!tgt) continue;
  await eda.pcb_PrimitiveAttribute.modify(id, { x: tgt[0], y: tgt[1], rotation: 0, alignMode: 5 });
  moved.push({ ref, x: tgt[0], y: tgt[1] });
}
await new Promise((r) => setTimeout(r, 800));

// ---- 2. 接口功能标注 + 板名（顶层丝印层 3） ----
const SILK = 3;
const labels = [
  ['5V',            150, 150, 40, 5],
  ['GND',            98, 385, 40, 5],
  ['3V3',           760, 150, 40, 5],
  ['GND',           886, 385, 40, 5],
  ['AMS1117-3.3',   200, 745, 32, 4],
];
const created = [];
for (const [text, x, y, fontSize, lineWidth] of labels) {
  const r = await eda.pcb_PrimitiveString.create(SILK, x, y, text, 'default', fontSize, lineWidth, 3, 0, false, 0, false, false)
    .catch((e) => ({ err: String(e) }));
  created.push({ text, ok: !!(r && r.getState_PrimitiveId), id: r && r.getState_PrimitiveId ? r.getState_PrimitiveId() : null, err: r && r.err ? r.err : null });
  await new Promise((r2) => setTimeout(r2, 300));
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1000));
return { moved, created };
