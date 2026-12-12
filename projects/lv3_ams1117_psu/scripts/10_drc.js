// Lv.3 PCB DRC 全量检查
// 确保 PCB 文档处于激活态（其它脚本可能切到了原理图）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
const tracks = await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => []);
const vias = await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => []);
const pours = await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => []);
const comps = await eda.pcb_PrimitiveComponent.getAllPrimitiveId().catch(() => []);
const passed = await eda.pcb_Drc.check(true, false, false);
let detail = null;
if (!passed) detail = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const vios = [];
if (detail && detail.violations) {
  for (const v of detail.violations) {
    vios.push({
      rule: v.ruleName, type: v.errorType, obj1: v.obj1Type, obj2: v.obj2Type,
      min: v.minDistance, clr: v.clearance, expl: v.explanation, pos: v.position,
    });
  }
}
const byType = {};
for (const v of vios) byType[v.type + '/' + v.obj1 + '-' + v.obj2] = (byType[v.type + '/' + v.obj1 + '-' + v.obj2] || 0) + 1;
return {
  passed, trackCount: tracks.length, viaCount: vias.length, pourCount: pours.length, compCount: comps.length,
  totalCount: detail?.totalCount, failedItems: detail?.failedItems,
  violationCount: vios.length, byType, violations: vios.slice(0, 40),
};
