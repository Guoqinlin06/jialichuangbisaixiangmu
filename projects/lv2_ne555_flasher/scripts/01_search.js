// Lv.2 器件检索：NE555 + 定时RC + LED限流 + 排针
const queries = ['NE555 SOIC-8','47k 0603','10uF 0603','10nF 0603','100nF 0603','220R 0603','LED 0603 red','排针 2P 2.54'];
const out=[];
for (const q of queries) {
  const r = await eda.lib_Device.search(q);
  out.push({q, count:Array.isArray(r)?r.length:0,
    top:(r||[]).slice(0,3).map(x=>({name:x.name,c:x.supplierId,sym:x.symbolName,fp:x.footprintName}))});
}
return out;
