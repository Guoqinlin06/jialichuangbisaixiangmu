// Lv.3 诊断：列出所有挂在导线上的网络标签（x, y, net）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

const wireIds = (await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [];
const wireNet = {};
for (const id of wireIds) {
  const w = await eda.sch_PrimitiveWire.get(id);
  wireNet[id] = { net: w?.getState_Net ? w.getState_Net() : null, line: w?.getState_Line ? w.getState_Line() : null };
}
const attrIds = (await eda.sch_PrimitiveAttribute.getAllPrimitiveId()) || [];
const labels = [];
for (const id of attrIds) {
  const a = await eda.sch_PrimitiveAttribute.get(id);
  const parent = a?.getState_ParentPrimitiveId ? a.getState_ParentPrimitiveId() : null;
  if (!parent || !wireNet[parent]) continue;
  const x = a?.getState_X ? a.getState_X() : null;
  const y = a?.getState_Y ? a.getState_Y() : null;
  if (x === null || x === undefined) continue; // 非标签属性（导线自身的 net 属性等）
  labels.push({ id, parent, x, y, net: wireNet[parent].net, line: wireNet[parent].line });
}
labels.sort((a, b) => (a.net || '').localeCompare(b.net || '') || a.x - b.x || a.y - b.y);
return { labelCount: labels.length, labels };
