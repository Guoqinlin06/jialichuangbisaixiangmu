// 诊断PCB焊盘网络状态
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const nets = await eda.pcb_Net.getAllNetNames ? await eda.pcb_Net.getAllNetNames() : 'no api';
// 读每个器件的焊盘网络
const out=[];
for (const c of comps.slice(0,3)) {
  const des = c.getState_Designator?.() || '?';
  const pads = [];
  try {
    const pids = await c.getAllPrimitiveId?.() || [];
    for (const pid of pids) {
      const pad = await eda.pcb_PrimitivePad.get(pid);
      pads.push({id:pid, net: pad?.getState_Net?.() || pad?.getState_NetName?.() || '?'});
    }
  } catch(e) { pads.push({err:String(e).slice(0,60)}); }
  out.push({des, padCount:pads.length, pads:pads.slice(0,8)});
}
return { compCount: ids.length, nets: Array.isArray(nets)?nets.slice(0,20):nets, samples: out,
  netApiKeys: Object.getOwnPropertyNames(eda.pcb_Net).slice(0,20) };
