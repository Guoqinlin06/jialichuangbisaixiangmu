// 探测pad对象的方法
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const c = comps.find(x=>x.getState_Designator?.()==='R1');
const pad = c.getState_Pads()[0];
const ms=[];
for (const k in pad) ms.push(k);
return { padKeys: Object.keys(pad), forIn: ms.slice(0,40), proto: Object.getOwnPropertyNames(Object.getPrototypeOf(pad)).slice(0,40), sample: JSON.stringify(pad).slice(0,300) };
