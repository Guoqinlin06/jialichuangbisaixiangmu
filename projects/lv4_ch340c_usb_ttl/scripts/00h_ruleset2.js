// 第二批探测：规则配置写回 / 规则集命名 相关接口
const cands = ['setRuleConfiguration', 'saveRuleConfiguration', 'writeRuleConfiguration', 'applyRuleConfiguration',
  'updateRuleConfiguration', 'importRuleConfiguration', 'exportRuleConfiguration', 'overwriteRuleConfiguration',
  'setRuleConfig', 'getRuleConfig', 'saveRuleConfig', 'setConfiguration', 'saveConfiguration',
  'getAllRuleConfiguration', 'getRuleSetsInfo', 'getPhysicsRuleSets', 'addRuleSetItem',
  'getDifferentialPairRules', 'setDifferentialPairRules', 'getNetClass', 'getAllNetClass', 'renameNetClass',
  'getNetRulesByClass', 'setNetClassRules', 'getCurrentRuleSet', 'getRuleSetByName'];
const out = { found: {} };
for (const n of cands) out.found[n] = typeof eda.pcb_Drc[n];

// 只写 targetNet + Differential Pair 引用，看是否能持久化为「配对关系」
const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
const mod = list.map((r) => {
  if (r.name === 'USB_DP') return { ...r, Track: 'copperThickness1oz', 'Differential Pair': 'differentialPair', targetNet: 'USB_DN' };
  if (r.name === 'USB_DN') return { ...r, Track: 'copperThickness1oz', 'Differential Pair': 'differentialPair', targetNet: 'USB_DP' };
  return r;
});
out.w = await eda.pcb_Drc.overwriteNetRules(mod).catch((e) => String(e).slice(0, 200));
const r2 = await eda.pcb_Drc.getNetRules();
const l2 = Array.isArray(r2) ? r2 : (r2 && r2.data) || [];
out.readback = l2.filter((x) => x.name === 'USB_DP' || x.name === 'USB_DN')
  .map((x) => ({ name: x.name, Track: x.Track, DP: x['Differential Pair'], targetNet: x.targetNet, lenTol: x['Net Length Tolerance'] }));
return out;
