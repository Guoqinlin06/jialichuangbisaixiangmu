// 导出原理图 SVG，用于确认 D1/D2 极性朝向与整体版式
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await eda.sch_Document.save();
const f = await eda.sch_ManufactureData.getSvgFile('lv3_sch', 'SVG');
const text = await f.text();
return { len: text.length, svg: text.slice(0, 200), full: text };
