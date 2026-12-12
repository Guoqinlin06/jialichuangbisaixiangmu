// 读取当前 PCB 设计规则配置（全量）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const name = await eda.pcb_Drc.getCurrentRuleConfigurationName();
const cfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const all = await eda.pcb_Drc.getAllRuleConfigurations().catch((e) => String(e));
const netRules = await eda.pcb_Drc.getNetRules().catch((e) => String(e));
const netClasses = await eda.pcb_Drc.getAllNetClasses().catch((e) => String(e));
return { name, cfgKeys: cfg ? Object.keys(cfg) : null, cfg, all, netRules, netClasses };
