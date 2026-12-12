// 探测 pcb_Drc 的网络类 / 规则覆写接口签名
const out = { names: [], probe: {} };
try { out.names = Object.keys(eda.pcb_Drc); } catch (e) { out.namesErr = String(e); }
const fnInfo = {};
for (const n of ['createNetClass', 'addNetToNetClass', 'getAllNetClasses', 'getNetRules', 'overwriteNetRules', 'deleteNetClass', 'getCurrentRuleConfiguration', 'getCurrentRuleConfigurationName']) {
  const f = eda.pcb_Drc[n];
  fnInfo[n] = { type: typeof f, len: (typeof f === 'function' ? f.length : null) };
}
out.fnInfo = fnInfo;
out.classes = await eda.pcb_Drc.getAllNetClasses().catch((e) => ({ err: String(e) }));
// 试探 createNetClass 的参数形态
const tries = [];
try { const r = await eda.pcb_Drc.createNetClass('PROBE_A'); tries.push({ call: 'createNetClass(name)', r: JSON.stringify(r).slice(0, 300) }); } catch (e) { tries.push({ call: 'createNetClass(name)', err: String(e).slice(0, 300) }); }
out.tries = tries;
out.classes2 = await eda.pcb_Drc.getAllNetClasses().catch((e) => ({ err: String(e) }));
return out;
