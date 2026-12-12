// 重新关联网络：激活原理图导出网表 -> 激活PCB -> setNetlist -> importChanges -> 检查
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
// 1) 原理图导出
await eda.sch_Document.save(); await eda.sch_Document.waitForAllDocsConsistent();
let tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
const f = await eda.sch_ManufactureData.getNetlistFile('nl', ESYS_NetlistType.JLCEDA_PRO);
const netText = await f.text();
// 2) PCB激活并setNetlist
tab = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
const setOk = await eda.pcb_Net.setNetlist(ESYS_NetlistType.JLCEDA_PRO, netText);
await new Promise(r=>setTimeout(r,1000));
// 3) importChanges
const imp = await eda.pcb_Document.importChanges(board.schematic.uuid, true);
await new Promise(r=>setTimeout(r,1500));
// 4) 导出图看pins是否关联
return { setOk, imp, netTextLen: netText.length };
