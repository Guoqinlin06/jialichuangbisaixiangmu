// 用 for...in 列出原型链上的方法
const out = {};
for (const k of Object.keys(eda).filter(k => !k.startsWith('_'))) {
  try {
    const obj = eda[k];
    if (!obj || typeof obj !== 'object') continue;
    const ms = [];
    for (const m in obj) if (/^(create|place|add|insert|set)/i.test(m)) ms.push(m);
    if (ms.length) out[k] = ms;
  } catch(e) {}
}
return out;
