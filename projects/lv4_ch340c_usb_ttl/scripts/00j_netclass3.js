// 在 PCB 文档激活态下建网络类 + 保存规则配置（无参）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 800));
}
const out = { tries: [] };
const T = async (label, fn) => {
  try { const r = await fn(); out.tries.push({ label, r: JSON.stringify(r === undefined ? 'undef' : r).slice(0, 160) }); }
  catch (e) { out.tries.push({ label, err: String(e).slice(0, 160) }); }
};
await T("create('USB_FS','',0)", () => eda.pcb_Drc.createNetClass('USB_FS', '', 0));
out.c1 = await eda.pcb_Drc.getAllNetClasses().catch((e) => String(e));
await T("create('USB_FS',{nets:[]},0)", () => eda.pcb_Drc.createNetClass('USB_FS', { nets: [] }, 0));
await T("create('USB_FS2','USB 全速差分对',1)", () => eda.pcb_Drc.createNetClass('USB_FS2', 'USB 全速差分对', 1));
out.c2 = await eda.pcb_Drc.getAllNetClasses().catch((e) => String(e));
await T("saveRuleConfiguration()", () => eda.pcb_Drc.saveRuleConfiguration());
out.c3 = await eda.pcb_Drc.getAllNetClasses().catch((e) => String(e));
return out;
