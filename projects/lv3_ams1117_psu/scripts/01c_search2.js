// Lv.3 补充检索：10uF 陶瓷电容 / 排针 / SS34 确认
const queries = ['10uF 0805', '10UF 16V X5R 0805', '2P2.54单排针', 'SS34 SMA', 'AMS1117-3.3 C2891839'];
const out = [];
for (const q of queries) {
  const r = await eda.lib_Device.search(q);
  out.push({
    q,
    count: Array.isArray(r) ? r.length : 0,
    top: (r || []).slice(0, 8).map((x) => ({
      name: x.name,
      c: x.supplierId,
      fp: x.footprintName,
      sym: x.symbolName,
    })),
  });
}
return out;
