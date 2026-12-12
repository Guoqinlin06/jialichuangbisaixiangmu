// Lv.4 完整选料：从 otherProperty 直接读 JLCPCB Part Class，优先基础库
const queries = [
  'CH340C',
  'USBLC6-2SC6',
  'Type-C 16P',
  'ME6211C33M5G-N',
  'ME6211C33M5G',
  'PZ254V-11-06P',
  'PZ254V-11-03P',
  'PZ254V-11-02P',
  'CL10B104KB8NNNC',   // 100nF 0603
  'CL21A106KAYNNNE',   // 10uF 0805
  '19-217/R6C-AL1M2VY/3T',
  '0603WAF1001T5E',    // 1k
  '0603WAF4700T5E',    // 470R
  '0603WAF5101T5E',    // 5.1k
];
const out = [];
for (const q of queries) {
  let r = [];
  try { r = await eda.lib_Device.search(q); } catch (e) { r = []; }
  out.push({
    q,
    count: Array.isArray(r) ? r.length : 0,
    rows: (r || []).slice(0, 6).map((x) => {
      const o = x.otherProperty || {};
      return {
        name: x.name,
        c: x.supplierId,
        fp: x.footprintName,
        cls: o['JLCPCB Part Class'] || '?',
        mfr: o['Manufacturer Part'] || '',
        ds: o['Datasheet'] || '',
        lib: x.libraryUuid,
      };
    }),
  });
}
return out;
