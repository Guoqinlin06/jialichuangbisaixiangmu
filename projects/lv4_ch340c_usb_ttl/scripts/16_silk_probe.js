// Lv.3 丝印诊断：列出 PCB 上所有属性图元（位号/器件值）及其位置、图层、旋转
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

const ids = (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || [];
const rows = [];
for (const id of ids) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a) continue;
  const g = (m) => { try { return a[m] ? a[m]() : null; } catch (e) { return null; } };
  rows.push({
    id,
    type: g('getState_AttributeType'),
    layer: g('getState_Layer'),
    x: g('getState_X'),
    y: g('getState_Y'),
    rot: g('getState_Rotation'),
    h: g('getState_Height'),
    w: g('getState_Width'),
    text: g('getState_Text') || g('getState_Value') || g('getState_Name'),
    parent: g('getState_ParentPrimitiveId'),
  });
}
return { count: rows.length, rows };
