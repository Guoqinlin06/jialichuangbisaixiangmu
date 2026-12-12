// 列出所有命名空间中含 create/place/add 的方法
const out = {};
for (const k of Object.keys(eda).filter(k => !k.startsWith('_'))) {
  try {
    const obj = eda[k];
    if (obj && typeof obj === 'object') {
      const ms = Object.keys(obj).filter(m => /^(create|place|add|insert)/i.test(m));
      if (ms.length) out[k] = ms;
    }
  } catch(e) {}
}
return out;
