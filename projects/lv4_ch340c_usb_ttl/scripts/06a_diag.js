const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
const tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
const f = await eda.sch_ManufactureData.getNetlistFile('nl', ESYS_NetlistType.JLCEDA_PRO);
const netText = await f.text();
return { netText };
