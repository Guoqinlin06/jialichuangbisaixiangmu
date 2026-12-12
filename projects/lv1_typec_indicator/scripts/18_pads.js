// 读PCB焊盘：坐标+网络
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const out=[];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  const pads=c.getState_Pads?.()||[];
  out.push({des, x:c.getState_X?.(), y:c.getState_Y?.(),
    pads: pads.map(p=>({num:p.number??p.pinNumber??p.num, net:p.net??p.netName, x:p.x, y:p.y,
      keys:Object.keys(p).slice(0,8)}))});
}
return {count:ids.length, out};
