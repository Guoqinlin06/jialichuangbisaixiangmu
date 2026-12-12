// 读取 PCB 器件与焊盘几何（mil）
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const out = [];
for (const c of comps) {
  const des = c.getState_Designator?.() || '?';
  const pid = c.getState_PrimitiveId();
  const ps = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(pid);
  out.push({
    des,
    pid,
    fp: c.getState_Footprint?.() || null,
    x: c.getState_X?.(),
    y: c.getState_Y?.(),
    rot: c.getState_Rotation?.(),
    layer: c.getState_Layer?.(),
    pins: (ps || []).map((p) => ({ num: p.padNumber, net: p.net, x: p.x, y: p.y })),
  });
}
return out;
