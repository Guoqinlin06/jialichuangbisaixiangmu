// 导出原理图网表并看其结构
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
const p = await eda.dmt_Project.getCurrentProjectInfo();
await eda.dmt_EditorControl.openDocument(p.data[0].schematic.page[0].uuid);
const f = await eda.sch_ManufactureData.getNetlistFile('nl', ESYS_NetlistType.JLCEDA_PRO);
const t = await f.text();
// 找网络段
const idx = t.indexOf('GND');
return { len: t.length, head: t.slice(0,400), gndCtx: t.slice(Math.max(0,idx-100), idx+400) };
