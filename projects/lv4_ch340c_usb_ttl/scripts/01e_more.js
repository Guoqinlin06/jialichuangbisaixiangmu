const queries = [
  '0603B104K500NT',
  'CC0603KRX7R9BB104',
  'TCC0603X7R104K500CT',
  'CL10B104KO8NNNC',
  'KT-0603R',
  'KT-0603G',
  '0603 红色 LED',
  '0603 绿色 LED',
  '19-217/GHC',
  '2.54 单排针 40P',
  'PZ254V-11-40P',
  '2.54-1*40',
];
const out = [];
for (const q of queries) {
  let r = [];
  try { r = await eda.lib_Device.search(q); } catch (e) { r = []; }
  out.push({
    q,
    count: Array.isArray(r) ? r.length : 0,
    rows: (r || []).slice(0, 8).map((x) => {
      const o = x.otherProperty || {};
      return { name: x.name, c: x.supplierId, fp: x.footprintName, cls: o['JLCPCB Part Class'] || '?', mfr: o['Manufacturer Part'] || '' };
    }),
  });
}
return out;
