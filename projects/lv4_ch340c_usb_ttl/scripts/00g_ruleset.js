// 探测规则集（rule set）相关接口 + 验证 netRules 值是否为「规则集名称引用」
const cands = ['getRuleSet', 'getRuleSets', 'getAllRuleSets', 'createRuleSet', 'addRuleSet', 'setRuleSet',
  'getRuleConfiguration', 'setCurrentRuleConfiguration', 'overwriteRuleConfiguration', 'createRuleConfiguration',
  'getRuleConfigurationNames', 'getAllRuleConfigurationName', 'addNetToNetClass', 'createNetClass',
  'getNetClassRules', 'setNetRules', 'getRuleNames', 'getRuleSetNames', 'getPhysicsRules', 'getSpacingRules'];
const found = {};
for (const n of cands) found[n] = typeof eda.pcb_Drc[n];
const out = { found };

// 1) 验证「值为规则集名称」假设
const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
const mod = list.map((r) => (r.name === 'USB_DP' ? { ...r, Track: 'copperThickness1oz' } : r));
out.w1 = await eda.pcb_Drc.overwriteNetRules(mod).catch((e) => String(e).slice(0, 200));
const r2 = await eda.pcb_Drc.getNetRules();
const l2 = Array.isArray(r2) ? r2 : (r2 && r2.data) || [];
out.readback = l2.filter((x) => x.name === 'USB_DP').map((x) => ({ Track: x.Track, targetNet: x.targetNet }));
return out;
