// 读取当前 netRules 全量，确认可覆写字段
const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
const pick = list.filter((r) => ['USB_DP', 'USB_DN', 'GND'].includes(r.name));
const keys = list.length ? Object.keys(list[0]) : [];
return { count: list.length, keys, sample: pick, allNames: list.map((r) => r.type + ':' + r.name).slice(0, 30) };
