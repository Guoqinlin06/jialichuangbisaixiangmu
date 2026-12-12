// Lv.3 修复 C1.2 悬空：旧 C1 残留的 GND 导线/标签（线段 [390,420,420,420]，锚点非引脚）
// 删除该导线后，在 C1.2(400,420) 重新打 GND 网络标签。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 800));

const del = await eda.sch_PrimitiveWire.delete('1c06e20041148960');
await new Promise((r) => setTimeout(r, 1500));

const add = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net: 'GND', x: 400, y: 420, rotation: 0, mirror: false });
await new Promise((r) => setTimeout(r, 1500));
await eda.sch_Document.waitForAllDocsConsistent();
await new Promise((r) => setTimeout(r, 1200));

const violations = await eda.sch_Drc.check(true, false, true);
const passed = await eda.sch_Drc.check(true, false, false);
const list = Array.isArray(violations) ? violations : [];
return {
  del,
  add: { ok: add?.ok, err: add?.error || null },
  wireCount: ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length,
  passed,
  violationCount: list.length,
  detail: list.map((v) => JSON.stringify(v).slice(0, 300)),
};
