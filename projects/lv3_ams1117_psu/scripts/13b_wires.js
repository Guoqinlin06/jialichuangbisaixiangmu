// Lv.3 诊断：列出全部导线（线段 + 网络）及其与引脚的对应关系
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

const compIds = (await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || [];
const pinMap = {};
for (const id of compIds) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const des = c?.value?.designator || '?';
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  for (const q of g?.value || []) pinMap[`${q.x},${q.y}`] = `${des}.${q.num}`;
}

const wireIds = (await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [];
const rows = [];
for (const id of wireIds) {
  const w = await eda.sch_PrimitiveWire.get(id);
  const line = w?.getState_Line ? w.getState_Line() : null;
  const net = w?.getState_Net ? w.getState_Net() : null;
  const a = line ? pinMap[`${line[0]},${line[1]}`] || null : null;
  const b = line ? pinMap[`${line[2]},${line[3]}`] || null : null;
  rows.push({ id, net, line, pinA: a, pinB: b });
}
return { pinCount: Object.keys(pinMap).length, wires: rows };
