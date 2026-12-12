// Lv.3 丝印诊断 v2：读位号文本的字号/对齐方式，并计算其包围盒与焊盘/走线/过孔的重叠
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const pads = [];
const desByComp = {};
for (const id of compIds) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  const des = c.getState_Designator();
  desByComp[id] = des;
  const ps = (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)) || [];
  for (const q of ps) pads.push({ ref: des, num: q.padNumber, x: q.x, y: q.y });
}

const attrIds = (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || [];
const texts = [];
for (const id of attrIds) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a) continue;
  const key = a.getState_Key ? a.getState_Key() : null;
  const val = a.getState_Value ? a.getState_Value() : null;
  if (a.getState_ValueVisible && a.getState_ValueVisible() !== true) continue;
  if (!val || String(val).length > 6) continue;
  texts.push({
    id, key, val, layer: a.getState_Layer(), x: a.getState_X(), y: a.getState_Y(),
    rot: a.getState_Rotation(), fontSize: a.getState_FontSize(), align: a.getState_AlignMode(),
    lineWidth: a.getState_LineWidth(), parent: a.getState_ParentPrimitiveId(),
    parentRef: desByComp[a.getState_ParentPrimitiveId()] || null,
  });
}
return { pads, texts };
