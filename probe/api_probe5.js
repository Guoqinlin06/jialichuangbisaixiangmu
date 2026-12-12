// 直接探测关键命名空间
const names = ['sch_PrimitiveComponent','sch_PrimitiveWire','sch_Document','pcb_PrimitiveComponent',
  'pcb_PrimitiveLine','pcb_PrimitiveVia','pcb_PrimitivePour','pcb_Document','pcb_Net',
  'dmt_Project','dmt_Schematic','dmt_Pcb','dmt_Board','sys_Timer','lib_Device'];
const out = {};
for (const n of names) {
  const obj = eda[n];
  if (!obj) { out[n] = 'MISSING'; continue; }
  const ks = [];
  for (const m in obj) ks.push(m);
  out[n] = ks.length ? ks.slice(0,50) : ('keys='+Object.keys(obj).length+'/'+typeof obj);
}
return out;
