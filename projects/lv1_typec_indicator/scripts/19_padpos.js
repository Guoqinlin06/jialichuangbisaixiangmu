// 读焊盘绝对坐标
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const out=[];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  const pads=c.getState_Pads?.()||[];
  const pp=[];
  for (const p of pads) {
    let pos=null;
    try { const obj=await eda.pcb_PrimitivePad.get(p.primitiveId);
      pos = { x: obj.getState_X?.(), y: obj.getState_Y?.(),
              pos: obj.getState_Position?.(), keys: Object.getOwnPropertyNames(obj).slice(0,10) };
    } catch(e){ pos={err:String(e).slice(0,60)}; }
    pp.push({num:p.padNumber, net:p.net, id:p.primitiveId, pos});
  }
  out.push({des, pads:pp});
}
return out;
