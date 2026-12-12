// 为 USB_DP / USB_DN 建立差分对规则（写进本工程的设计规则配置，持久化）
// 规则值（1oz 铜 / 1.6mm 两层板）：
//   线宽 0.254mm(10mil) / 差分间距 0.2032mm(8mil) / 等长容差 0.254mm(10mil)
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const out = { before: null, after: null, drc: null };

const cfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const tpl = cfg.config.Physics['Differential Pair'];
const mkDP = () => {
  const o = JSON.parse(JSON.stringify(tpl));
  const f = o.differentialPair.form;
  f.strokeWidthTables.data['1'] = { minValue: 0.1524, defaultValue: 0.254, maxValue: 0.508 };
  f.diffPairSpacingTables.data['1'] = { minValue: 0.1524, defaultValue: 0.2032, maxValue: 0 };
  f.differentailPairLenTolerMax = 0.254;
  f.toleranceUnit = 'mm';
  o.differentialPair.isSetDefault = false;
  return o;
};
const mkWidth = () => ({
  copperThickness1oz: {
    editName: 'copperThickness1oz', unit: 'mm', isSetDefault: false,
    form: { status: 1, data: { 1: { minValue: 0.1524, defaultValue: 0.254, maxValue: 0.508 } } },
  },
});

const rules = await eda.pcb_Drc.getNetRules();
const list = Array.isArray(rules) ? rules : (rules && rules.data) || [];
out.before = list.filter((r) => r.name === 'USB_DP' || r.name === 'USB_DN');

const modified = list.map((r) => {
  if (r.name === 'USB_DP') return { ...r, Track: mkWidth(), 'Differential Pair': mkDP(), 'Net Length Tolerance': { netLengthTolerance: 0.254 }, 'Safe Spacing': 'default', targetNet: 'USB_DN' };
  if (r.name === 'USB_DN') return { ...r, Track: mkWidth(), 'Differential Pair': mkDP(), 'Net Length Tolerance': { netLengthTolerance: 0.254 }, 'Safe Spacing': 'default', targetNet: 'USB_DP' };
  return r;
});
try {
  const w = await eda.pcb_Drc.overwriteNetRules(modified);
  out.write = JSON.stringify(w === undefined ? 'undefined' : w).slice(0, 300);
} catch (e) { out.writeErr = String(e).slice(0, 400); }

await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 2500));
const rules2 = await eda.pcb_Drc.getNetRules();
const list2 = Array.isArray(rules2) ? rules2 : (rules2 && rules2.data) || [];
out.after = list2.filter((r) => r.name === 'USB_DP' || r.name === 'USB_DN').map((r) => ({
  name: r.name, targetNet: r.targetNet,
  track: r.Track && r.Track.copperThickness1oz ? r.Track.copperThickness1oz.form.data['1'] : r.Track,
  lenTol: r['Net Length Tolerance'],
  dp: r['Differential Pair'] && r['Differential Pair'].differentialPair ? {
    width: r['Differential Pair'].differentialPair.form.strokeWidthTables.data['1'],
    spacing: r['Differential Pair'].differentialPair.form.diffPairSpacingTables.data['1'],
    tol: r['Differential Pair'].differentialPair.form.differentailPairLenTolerMax,
    isDefault: r['Differential Pair'].differentialPair.isSetDefault,
  } : r['Differential Pair'],
}));

const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance, clr: v.clearance }));
out.drc = { count: vios.length, vios };
return out;
