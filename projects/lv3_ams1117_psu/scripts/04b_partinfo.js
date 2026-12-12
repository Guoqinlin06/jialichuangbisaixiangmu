// 确认 SS34 / LED / AMS1117 的引脚极性定义（符号引脚名 + 封装焊盘名）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const out = [];
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  out.push({
    designator: v.designator,
    name: v.name,
    keys: Object.keys(v),
    footprint: v.footprint || v.footprintName || null,
    symbol: v.symbol || v.symbolName || null,
    supplierId: v.supplierId || v.lcsc || null,
  });
}
return out;
