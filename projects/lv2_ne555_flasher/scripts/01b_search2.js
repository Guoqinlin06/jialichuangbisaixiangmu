// 精确搜索 NE555 / 10uF / 排针2P
const queries = ['NE555','NE555D','555 定时器','10uF 16V 0805','10uF X5R','10uF 陶瓷','1x2 排针 2.54','HDR 1x2','PinHeader_1x2'];
const out=[];
for (const q of queries) {
  const r = await eda.lib_Device.search(q);
  out.push({q, count:Array.isArray(r)?r.length:0,
    top:(r||[]).slice(0,4).map(x=>({name:x.name,c:x.supplierId,fp:x.footprintName}))});
}
return out;
