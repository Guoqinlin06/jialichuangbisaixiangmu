const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const out = [];
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const v = c?.value || {};
  const pr = v.properties || {};
  out.push({
    ref: v.designator,
    keys: Object.keys(pr),
    device: pr['Device'] || null,
    fp: pr['Footprint'] || null,
    name: pr['DeviceName'] || null,
    fpName: pr['FootprintName'] || null,
  });
}
const erc = await eda.sch_Drc.check(true, false, true);
const list = Array.isArray(erc) ? erc : [];
const warns = list.filter((e) => e.type === 'warn');
return { out, warnSample: warns.slice(0, 8), total: list.length, types: list.reduce((a, e) => (a[e.rule] = (a[e.rule] || 0) + 1, a), {}) };
