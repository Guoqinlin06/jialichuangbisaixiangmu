// 只读：列出所有 eda 命名空间及包含 component/place/create 的方法
const ns = Object.keys(eda).filter(k => k.startsWith('eda.') === false);
const out = {};
for (const k of ns) {
  try {
    const obj = eda[k];
    if (obj && typeof obj === 'object') {
      const ms = Object.keys(obj).filter(m => /component|place|create|import|symbol|net|line|wire|text/i.test(m));
      if (ms.length) out[k] = ms.slice(0, 40);
    }
  } catch(e) {}
}
return { namespaces: ns.length, out };
