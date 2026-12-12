const out = {};
out.keys = Object.keys(eda).filter(k => /pcb|rule|route|auto/i.test(k));
out.detail = {};
for (const k of out.keys) {
  try {
    const o = eda[k];
    if (o && typeof o === 'object') out.detail[k] = Object.keys(o);
    else out.detail[k] = typeof o;
  } catch (e) { out.detail[k] = 'ERR ' + String(e); }
}
return out;
