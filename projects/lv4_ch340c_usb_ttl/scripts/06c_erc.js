const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const erc = await eda.sch_Drc.check(true, false, true);
const list = Array.isArray(erc) ? erc : [];
// 网表
const board = p.data[0];
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
const f = await eda.sch_ManufactureData.getNetlistFile('nl', ESYS_NetlistType.JLCEDA_PRO);
const netText = await f.text();
const nl = JSON.parse(netText);
const summary = {};
for (const [uq, c] of Object.entries(nl.components)) {
  const des = c.props.Designator;
  for (const pin of Object.values(c.pinInfoMap || {})) {
    const n = pin.net || '';
    (summary[n] = summary[n] || []).push(`${des}.${pin.number}`);
  }
}
for (const k of Object.keys(summary)) summary[k].sort();
return { erc: list, netText, nets: summary };
