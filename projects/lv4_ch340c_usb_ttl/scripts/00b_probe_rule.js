// 探测设计规则相关方法（非枚举成员）
const cands = [
  [['pcb_Drc'], ['getDesignRule', 'getRules', 'getRule', 'setRule', 'getDesignRules', 'getDrcRule', 'getClearance', 'setClearance', 'getConfig', 'getSetting']],
  [['pcb_Document'], ['getDesignRule', 'getRules', 'getDocumentInfo', 'getNetclass', 'getNetClass', 'getCopperWeight', 'getLayerStack']],
  [['dmt_Pcb'], ['getDesignRule', 'getRules', 'getPcbInfo', 'getSetting']],
  [['pcb_Net'], ['getNetclass', 'getNetClass', 'getAllNet', 'getNetName', 'getNetclassOfNet', 'setNetclass']],
  [['dmt_Project'], ['getDesignRule', 'getRules', 'getProjectSetting']],
];
const out = {};
for (const [path, names] of cands) {
  const key = path[0];
  const o = eda[key];
  for (const n of names) {
    try {
      const v = o[n];
      out[key + '.' + n] = typeof v === 'function' ? 'FN/' + v.length : typeof v;
    } catch (e) { out[key + '.' + n] = 'ERR'; }
  }
}
// 同时把所有以 get 开头的可见成员列出来
const vis = {};
for (const [path] of cands) {
  const key = path[0];
  try {
    const proto = Object.getOwnPropertyNames(Object.getPrototypeOf(eda[key]) || {});
    vis[key] = proto.filter((x) => /rule|clear|netclass|design|width/i.test(x));
  } catch (e) { vis[key] = 'ERR'; }
}
return { out, vis };
