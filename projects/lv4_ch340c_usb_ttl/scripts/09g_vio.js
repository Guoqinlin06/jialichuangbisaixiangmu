// 导出 DRC 逐条明细（含对象父器件与网络），用于精确定位
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
// 建立 primitiveId -> 位号/网络 的映射
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const refByComp = {}, netByComp = {};
const pinNet = {};
for (const c of comps) {
  const cid = c.getState_PrimitiveId();
  refByComp[cid] = c.getState_Designator();
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid)) || []) {
    pinNet[q.primitiveId] = { ref: refByComp[cid], num: q.padNumber, net: q.net };
  }
}
const det = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const list = (det.violations || []).map((v) => {
  const o1 = v.obj1 || {}, o2 = v.obj2 || {};
  const pid1 = o1.primitiveId || o1.id, pid2 = o2.primitiveId || o2.id;
  return {
    type: v.errorType, o1t: v.obj1Type, o2t: v.obj2Type,
    pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null,
    min: v.minDistance, clr: v.clearance,
    net1: o1.net ?? pinNet[pid1]?.net ?? null,
    net2: o2.net ?? pinNet[pid2]?.net ?? null,
    ref1: pinNet[pid1] ? pinNet[pid1].ref + '.' + pinNet[pid1].num : (o1.parentComponentDesignator || null),
    ref2: pinNet[pid2] ? pinNet[pid2].ref + '.' + pinNet[pid2].num : (o2.parentComponentDesignator || null),
    o1keys: Object.keys(o1).slice(0, 24),
  };
});
// 按网络聚合 No Connection
const nc = {};
for (const v of list) if (v.type === 'No Connection') {
  const k = (v.net1 ?? '?') + '|' + v.o1t + '|' + (v.ref1 || v.pos);
  nc[k] = (nc[k] || 0) + 1;
}
return { count: list.length, list, ncKeys: Object.keys(nc).slice(0, 60) };
