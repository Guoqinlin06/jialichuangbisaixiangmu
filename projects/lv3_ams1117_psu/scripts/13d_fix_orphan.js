// Lv.3 修复：删除旧 C2 残留的 2 条导线（连带清除其上的孤立网络标签）
// 判定依据（13b/13c 实测）：标签 3V3@(680,370) 与 GND@(680,450) 挂在导线
//   861b198fd5f39a86 [680,400,680,370]
//   3da06eafe20f743f [680,440,680,470]
// 上，二者端点均不落在任何现存器件引脚上（旧 C2 竖放时的引脚位置）。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 800));

const TARGET = ['861b198fd5f39a86', '3da06eafe20f743f'];
const before = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;
const results = [];
for (const id of TARGET) {
  const ok = await eda.sch_PrimitiveWire.delete(id);
  results.push({ id, ok });
  await new Promise((r) => setTimeout(r, 600));
}
await new Promise((r) => setTimeout(r, 1500));
const after = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;

// 删除后复查是否还有端点不落在引脚上的导线
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const compIds = (await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || [];
const pinMap = {};
for (const id of compIds) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const des = c?.value?.designator || '?';
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  for (const q of g?.value || []) pinMap[`${q.x},${q.y}`] = `${des}.${q.num}`;
}
const wireIds = (await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [];
const remain = [];
for (const id of wireIds) {
  const w = await eda.sch_PrimitiveWire.get(id);
  const line = w?.getState_Line ? w.getState_Line() : null;
  const net = w?.getState_Net ? w.getState_Net() : null;
  const onPin = line && (pinMap[`${line[0]},${line[1]}`] || pinMap[`${line[2]},${line[3]}`]);
  if (!onPin) remain.push({ id, net, line });
}
return { before, after, results, remainOrphan: remain };
