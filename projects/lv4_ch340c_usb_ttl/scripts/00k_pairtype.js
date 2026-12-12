// 最后一试：把 type 改为 diffPair + targetNet 配对
const out = {};
const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
const mod = list.map((r) => {
  if (r.name === 'USB_DP') return { ...r, type: 'diffPair', Track: 'copperThickness1oz', 'Differential Pair': 'differentialPair', targetNet: 'USB_DN' };
  if (r.name === 'USB_DN') return { ...r, type: 'diffPair', Track: 'copperThickness1oz', 'Differential Pair': 'differentialPair', targetNet: 'USB_DP' };
  return r;
});
out.w = await eda.pcb_Drc.overwriteNetRules(mod).catch((e) => String(e).slice(0, 200));
await eda.pcb_Document.save().catch(() => null);
await new Promise((r) => setTimeout(r, 1500));
const r2 = await eda.pcb_Drc.getNetRules();
const l2 = Array.isArray(r2) ? r2 : (r2 && r2.data) || [];
out.after = l2.filter((x) => x.name === 'USB_DP' || x.name === 'USB_DN')
  .map((x) => ({ name: x.name, type: x.type, Track: x.Track, DP: x['Differential Pair'], target: x.targetNet }));
return out;
