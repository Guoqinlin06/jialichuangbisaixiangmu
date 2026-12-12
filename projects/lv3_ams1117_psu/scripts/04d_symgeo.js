// 确认 SS34(D1) 与 LED(D2) 的符号引脚极性：读取符号几何
const out = {};
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  if (v.designator !== 'D1' && v.designator !== 'D2') continue;
  const symUuid = v.properties?.Symbol;
  let geo = null;
  try { geo = await eda.lib_Symbol.getGeometry({ libraryUuid: '0819f05c4eef4c71ace90d822a990e87', symbolUuid: symUuid }); } catch (e) { geo = { error: String(e) }; }
  out[v.designator] = { symUuid, name: v.properties?.['LCSC Part Name'], geo: JSON.stringify(geo).slice(0, 2500) };
}
return out;
