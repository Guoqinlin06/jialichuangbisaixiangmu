// 导出原理图引脚坐标 + 网络名（用于渲染连线）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId:p.uuid, schematicName:p.data[0].schematic.name, pageName:p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const comps=[];
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({...ctx, primitiveId:id});
  const g = await eda.sch_SourcePin.getGeometry({...ctx, primitiveId:id});
  const des = c?.value?.designator || '?';
  const pins = (g?.value||[]).map(x=>({num:x.pinNumber,name:x.pinName,x:x.x,y:x.y}));
  comps.push({ref:des,pins});
}
return comps;
