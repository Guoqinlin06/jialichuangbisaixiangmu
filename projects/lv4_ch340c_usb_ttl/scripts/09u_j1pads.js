{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const comps = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const out = [];
for (const id of comps) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  if (!c || c.getState_Designator() !== 'J1') continue;
  out.push({ comp: { x: c.getState_X(), y: c.getState_Y(), rot: c.getState_Rotation() } });
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)) || []) {
    out.push({ num: q.padNumber, net: q.net, x: +(+q.x).toFixed(1), y: +(+q.y).toFixed(1), pad: q.pad, hole: q.hole, padId: q.primitiveId, type: q.padType });
  }
}
return out;
