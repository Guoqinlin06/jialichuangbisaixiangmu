// Lv.4 精确检索基础库料 + 确认 JLCPCB Part Class
const queries = [
  '0603WAF1001T5E',   // 1k 1%
  '0603WAF5101T5E',   // 5.1k 1%
  '0603WAF4700T5E',   // 470R 1%
  'CL10B104KB8NNNC',  // 100nF 0603 X7R
  'CL21A106KAYNNNE',  // 10uF 0805 X5R
  '19-217/R6C',       // 红色 LED 0603
  'PZ254V-11-06P',    // 6P 2.54 排针
  'PZ254V-11-03P',    // 3P 2.54 排针
  'PZ254V-11-02P',    // 2P 2.54 排针
  '2.54-1*6',
  '2.54-1*3',
  '2.54-1*2',
];
const out = [];
for (const q of queries) {
  let r = [];
  try { r = await eda.lib_Device.search(q); } catch (e) { r = []; }
  const rows = [];
  for (const x of (r || []).slice(0, 6)) {
    let props = null;
    try {
      const dev = await eda.lib_Device.get(x.uuid || x.deviceUuid || x.id);
      props = dev && dev.properties ? dev.properties : null;
    } catch (e) { props = null; }
    rows.push({
      name: x.name,
      c: x.supplierId,
      fp: x.footprintName,
      cls: props ? (props['JLCPCB Part Class'] || props['Part Class'] || '?') : '?',
      mfr: props ? (props['Manufacturer Part'] || props['Manufacturer Part Number'] || '') : '',
    });
  }
  out.push({ q, count: Array.isArray(r) ? r.length : 0, rows });
}
return out;
