// Lv.3 丝印微调：U1 位号再下移，拉开与 SOT-223 封装轮廓线的间距
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 800));
const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const refById = {};
for (const id of compIds) { const c = await eda.pcb_PrimitiveComponent.get(id); refById[id] = c.getState_Designator(); }
const out = [];
for (const id of (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || []) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a || a.getState_Key() !== 'Designator') continue;
  if (refById[a.getState_ParentPrimitiveId()] !== 'U1') continue;
  await eda.pcb_PrimitiveAttribute.modify(id, { x: 630, y: 110, rotation: 0, alignMode: 5 });
  out.push({ ref: 'U1', x: 630, y: 110 });
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
return { out };
