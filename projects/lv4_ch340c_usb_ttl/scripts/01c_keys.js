// 探测 lib_Device.search 返回对象结构（拿 Basic Part 标记）
const r = await eda.lib_Device.search('CH340C');
const first = (r || [])[0] || {};
const keys = Object.keys(first);
let other = null;
try { other = first.otherProperty; } catch (e) { other = 'ERR'; }
// 再试 lib_Device 上所有方法
const methods = [];
let proto = eda.lib_Device;
for (const k in proto) methods.push(k);
return { keys, other, methods, sample: first };
