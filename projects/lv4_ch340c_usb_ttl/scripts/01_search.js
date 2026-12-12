// Lv.4 器件检索：CH340C / USBLC6-2SC6 / Type-C 16P / LDO / 排针 / 电容 / LED
const queries = [
  'CH340C',
  'CH340',
  'USBLC6-2SC6',
  'USBLC6',
  'Type-C 16P',
  'TYPE-C-16P',
  'ME6211C33',
  'ME6211',
  '排针 6P 2.54',
  '排针 3P 2.54',
  '排针 2P 2.54',
  '100nF 0603',
  '10uF 0805',
  'LED 0603 red',
  'LED 0603 green',
  '1k 0603',
  '470R 0603',
  '5.1k 0603',
];
const out = [];
for (const q of queries) {
  let r = [];
  let err = null;
  try {
    r = await eda.lib_Device.search(q);
  } catch (e) {
    err = String(e);
  }
  out.push({
    q,
    err,
    count: Array.isArray(r) ? r.length : 0,
    top: (r || []).slice(0, 8).map((x) => ({
      name: x.name,
      c: x.supplierId,
      sym: x.symbolName,
      fp: x.footprintName,
    })),
  });
}
return out;
