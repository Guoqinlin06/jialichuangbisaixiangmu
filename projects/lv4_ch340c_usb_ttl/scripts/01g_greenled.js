const qs = ['LED 0603 green', 'KT-0603G', '19-217/GHC', '绿色 LED 0603'];
const out = [];
for (const q of qs) {
  let r = [], err = null;
  try { r = await eda.lib_Device.search(q); } catch (e) { err = String(e); }
  out.push({ q, err, count: Array.isArray(r) ? r.length : 0,
    top: (r || []).slice(0, 8).map((x) => ({ name: x.name, c: x.supplierId, fp: x.footprintName })) });
}
return out;
