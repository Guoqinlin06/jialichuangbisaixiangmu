// Lv.4 原理图 → PCB：导出网表 → setNetlist → importChanges
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
let tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
const f = await eda.sch_ManufactureData.getNetlistFile('nl', ESYS_NetlistType.JLCEDA_PRO);
const netText = await f.text();
tab = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
const setOk = await eda.pcb_Net.setNetlist(ESYS_NetlistType.JLCEDA_PRO, netText);
await new Promise((r) => setTimeout(r, 1200));
const imp = await eda.pcb_Document.importChanges(board.schematic.uuid, true);
await new Promise((r) => setTimeout(r, 2000));
const compIds = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const nets = await eda.pcb_Net.getAllNetsName();
const des = [];
for (const id of compIds) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  des.push({ d: c.getState_Designator(), x: c.getState_X(), y: c.getState_Y(), rot: c.getState_Rotation() });
}
des.sort((a, b) => String(a.d).localeCompare(String(b.d)));
return { setOk, imp, netTextLen: netText.length, compCount: compIds.length, nets, des };
