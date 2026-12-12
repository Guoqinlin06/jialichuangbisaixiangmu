// Lv.1 完整检查：保存后读走线/过孔 + 完整DRC违规列表
await eda.pcb_Document.save();
await new Promise(r=>setTimeout(r,500));
const tracks = await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(()=>[]);
const vias = await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(()=>[]);
const comps = await eda.pcb_PrimitiveComponent.getAllPrimitiveId().catch(()=>[]);
const passed = await eda.pcb_Drc.check(true,false,false);
let detail = null;
if (!passed) detail = await eda.pcb_Drc.checkDetailed().catch(e=>({error:String(e)}));
const vios = [];
if (detail && detail.violations) {
  for (const v of detail.violations) vios.push({rule:v.ruleName, type:v.errorType,
    obj1:v.obj1Type, obj2:v.obj2Type, min:v.minDistance, clr:v.clearance,
    expl:v.explanation, pos:v.position});
}
return { passed, trackCount: tracks.length, viaCount: vias.length, compCount: comps.length,
  totalCount: detail?.totalCount, failedItems: detail?.failedItems,
  violationCount: vios.length, violations: vios.slice(0,30) };
