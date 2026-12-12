const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: ids[4] });
const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: ids[4] });
return { ref: c?.value?.designator, pin0: (g?.value || [])[0], keys: Object.keys((g?.value || [])[0] || {}) };
