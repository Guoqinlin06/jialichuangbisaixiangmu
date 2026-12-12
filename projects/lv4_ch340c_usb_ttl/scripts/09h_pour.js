// 探测铺铜重建/刷新相关 API，并检查当前铺铜状态
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 400));
}
const out = {};
for (const key of ['pcb_PrimitivePour', 'pcb_PrimitivePoured', 'pcb_Document', 'pcb_PrimitiveFill']) {
  try {
    const proto = Object.getOwnPropertyNames(Object.getPrototypeOf(eda[key]) || {});
    out[key] = proto.filter((x) => typeof eda[key][x] === 'function' || x.startsWith('rebuild') || x.startsWith('repour'));
  } catch (e) { out[key] = 'ERR'; }
}
const ids = (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || [];
out.pourIds = ids;
out.pourInfo = [];
for (const id of ids) {
  const p = await eda.pcb_PrimitivePour.get(id).catch((e) => String(e));
  out.pourInfo.push(p && typeof p === 'object' ? { keys: Object.keys(p), net: p.net, layer: p.layer, method: p.pourFillMethod, id: p.primitiveId } : String(p));
}
return out;
