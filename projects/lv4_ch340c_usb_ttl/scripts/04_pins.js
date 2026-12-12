// Lv.4 读取所有器件引脚（正确写法：sch_SourcePin.getGeometry 传器件 id，返回 pin 数组）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const out = [];
for (const id of ids) {
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  out.push({
    ref: v.designator || '?',
    name: v.name || '',
    pins: (g?.value || []).map((x) => ({ num: x.pinNumber, name: x.pinName, x: x.x, y: x.y })),
  });
}
out.sort((a, b) => a.ref.localeCompare(b.ref));
return out;
