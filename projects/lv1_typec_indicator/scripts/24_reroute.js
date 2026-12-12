// Lv.1 重新布线：全部顶层(layer1)直连，避免跨层无过孔
for (const id of await eda.pcb_PrimitiveLine.getAllPrimitiveId()) await eda.pcb_PrimitiveLine.delete(id);
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const pins=[];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for (const p of ps) if (p.net) pins.push({des,num:p.padNumber,net:p.net,x:p.x,y:p.y});
}
const byNet={}; for(const p of pins)(byNet[p.net]||=[]).push(p);
let created=0; const errors=[];
for (const [net,ps] of Object.entries(byNet)) {
  if(ps.length<2) continue;
  const remaining=ps.slice(1); let cur=ps[0];
  const width=['GND','5V','VBUS_IN'].includes(net)?16:10;
  while(remaining.length){
    let bi=0,bd=Infinity;
    for(let i=0;i<remaining.length;i++){const d=Math.hypot(remaining[i].x-cur.x,remaining[i].y-cur.y);if(d<bd){bd=d;bi=i;}}
    const nxt=remaining.splice(bi,1)[0];
    const r=await eda.pcb_PrimitiveLine.create(net,1,cur.x,cur.y,nxt.x,nxt.y,width,false).catch(e=>({err:String(e)}));
    if(r&&r.getState_PrimitiveId)created++; else errors.push({net,e:String(r?.err||r).slice(0,60)});
    cur=nxt;
  }
}
return {created,errors,nets:Object.keys(byNet)};
