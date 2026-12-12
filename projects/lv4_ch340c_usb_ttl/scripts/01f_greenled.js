const r = await eda.lib_Device.search('绿色LED', { limit: 30 }).catch((e) => ({ err: String(e) }));
const arr = Array.isArray(r) ? r : (r && r.data) || [];
const rows = [];
for (const d of arr) {
  const g = (m, k) => { try { return typeof d[m] === 'function' ? d[m]() : d[k]; } catch (e) { return null; } };
  rows.push({
    name: g('getName', 'name'), supplierId: g('getSupplierId', 'supplierId'),
    cls: (d.properties && (d.properties['JLCPCB Part Class'] || d.properties['partClass'])) || g('getPartClass', 'partClass'),
    fp: (d.properties && d.properties['Supplier Footprint']) || null,
    desc: (d.properties && d.properties['Description']) || g('getDescription', 'description'),
  });
}
return { count: rows.length, rows };
