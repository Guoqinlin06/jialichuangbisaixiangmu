// 按名称搜索立创常备料，取C编号/符号/封装
const queries = ['TYPE-C 16P','5.1k 0603','330R 0603','自恢复保险丝 0.5A','LED 0603 red'];
const out = [];
for (const q of queries) {
  const r = await eda.lib_Device.search(q);
  out.push({ q, count: Array.isArray(r)?r.length:0,
    top: (r||[]).slice(0,3).map(x=>({name:x.name, c:x.supplierId, sym:x.symbolName, fp:x.footprintName})) });
}
return out;
