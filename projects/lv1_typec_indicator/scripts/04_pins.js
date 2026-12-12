// 读所有器件引脚坐标
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const out = [];
for (const id of ids) {
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const des = c && c.ok ? (c.value?.designator || '') : '';
  out.push({ designator: des, ok: !!(g && g.ok),
    pins: g && g.ok ? g.value.map(x=>({num:x.pinNumber,name:x.pinName,x:x.x,y:x.y,side:x.side})) : (g?.error||'err') });
}
return { count: ids.length, out };
