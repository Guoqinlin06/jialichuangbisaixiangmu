const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const tab = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise((r) => setTimeout(r, 800));
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const out = [];
for (const c of comps) {
  const des = c.getState_Designator?.() || '?';
  const pid = c.getState_PrimitiveId();
  const ps = (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pid)) || [];
  out.push({
    des, pid,
    x: c.getState_X?.(), y: c.getState_Y?.(), rot: c.getState_Rotation?.(),
    fp: c.getState_Footprint?.(),
    pins: ps.map((q) => ({ num: q.padNumber, net: q.net, x: q.x, y: q.y, pad: q.pad, hole: q.hole, layer: q.layer, el: q.padType, rot: q.rotation })),
  });
}
out.sort((a, b) => String(a.des).localeCompare(String(b.des)));
return out;
