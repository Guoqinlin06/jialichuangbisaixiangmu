// 用getAllPinsByPrimitiveId读带坐标的引脚
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const out=[];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  let pins=null;
  try { pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()); }
  catch(e){ pins={err:String(e).slice(0,80)}; }
  out.push({des, pins});
}
return out;
