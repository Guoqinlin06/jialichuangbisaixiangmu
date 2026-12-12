const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const out = [];
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  const pr = v.properties || {};
  out.push({ ref: v.designator, channel: pr['Channel ID'], group: pr['Group ID'], unique: pr['Unique ID'], part: pr['Supplier Part'] });
}
return out.sort((a, b) => String(a.ref).localeCompare(String(b.ref)));
