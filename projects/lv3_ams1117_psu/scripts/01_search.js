// Lv.3 器件检索：AMS1117-3.3 / SS34 / 10uF / 22uF / LED / 限流电阻 / 排针
const queries = [
  'AMS1117-3.3',
  'AMS1117',
  'SS34',
  '10uF 0805 16V',
  '22uF 0805',
  '22uF 0603',
  'LED 0603 red',
  '330R 0603',
  '排针 2P 2.54',
];
const out = [];
for (const q of queries) {
  const r = await eda.lib_Device.search(q);
  out.push({
    q,
    count: Array.isArray(r) ? r.length : 0,
    top: (r || []).slice(0, 5).map((x) => ({
      name: x.name,
      c: x.supplierId,
      sym: x.symbolName,
      fp: x.footprintName,
    })),
  });
}
return out;
