// 配合 saveRuleConfiguration 持久化差分对规则
const out = { steps: [] };
const readPair = async () => {
  const r = await eda.pcb_Drc.getNetRules();
  const l = Array.isArray(r) ? r : (r && r.data) || [];
  return l.filter((x) => x.name === 'USB_DP' || x.name === 'USB_DN')
    .map((x) => ({ name: x.name, Track: x.Track, DP: x['Differential Pair'], targetNet: x.targetNet, lenTol: x['Net Length Tolerance'], lenRange: x['Net Length Range'] }));
};

const cfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
// 在规则配置里新增一个命名规则集 USB_FS_DP（先把配置对象本身改掉，再 save）
const phys = cfg.config.Physics;
out.physKeys = Object.keys(phys);
const tpl = phys['Differential Pair'];
out.tplKeys = Object.keys(tpl);
if (!tpl.USB_FS_DP) {
  const set = JSON.parse(JSON.stringify(tpl.differentialPair));
  set.editName = 'USB_FS_DP';
  set.isSetDefault = false;
  set.form.strokeWidthTables.data['1'] = { minValue: 0.1524, defaultValue: 0.254, maxValue: 0.508 };
  set.form.diffPairSpacingTables.data['1'] = { minValue: 0.1524, defaultValue: 0.2032, maxValue: 0 };
  set.form.differentailPairLenTolerMax = 0.254;
  tpl.USB_FS_DP = set;
  out.addedSet = true;
}
out.saveCfg = await eda.pcb_Drc.saveRuleConfiguration(cfg).catch((e) => String(e).slice(0, 300));
await new Promise((r) => setTimeout(r, 800));

const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
const mod = list.map((r) => {
  if (r.name === 'USB_DP') return { ...r, Track: 'copperThickness1oz', 'Differential Pair': 'USB_FS_DP', targetNet: 'USB_DN' };
  if (r.name === 'USB_DN') return { ...r, Track: 'copperThickness1oz', 'Differential Pair': 'USB_FS_DP', targetNet: 'USB_DP' };
  return r;
});
out.w = await eda.pcb_Drc.overwriteNetRules(mod).catch((e) => String(e).slice(0, 200));
out.saveCfg2 = await eda.pcb_Drc.saveRuleConfiguration(cfg).catch((e) => String(e).slice(0, 300));
await new Promise((r) => setTimeout(r, 800));
out.after = await readPair();

// 配置里是否留下了新规则集
const cfg2 = await eda.pcb_Drc.getCurrentRuleConfiguration();
out.setsInCfg = Object.keys(cfg2.config.Physics['Differential Pair']);
return out;
