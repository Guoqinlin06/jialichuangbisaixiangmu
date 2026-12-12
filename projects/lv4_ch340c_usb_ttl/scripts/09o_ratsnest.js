// 判断 "No Connection" 是不是真的未连通：查未布线网络表（ratsnest）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const before = await eda.pcb_Document.getCalculatingRatlineStatus().catch((e) => 'ERR ' + String(e));
let rl = null, rlErr = null;
try { rl = await eda.pcb_Document.getRatlines(); } catch (e) { rlErr = String(e); }
const rlList = Array.isArray(rl) ? rl : (rl && rl.value) || [];
const sample = rlList.slice(0, 12).map((r) => (r && typeof r === 'object' ? { net: r.net, p1: r.x1 !== undefined ? [r.x1, r.y1] : null, keys: Object.keys(r).slice(0, 12) } : r));
// 两次 DRC 看是否稳定
const p1 = await eda.pcb_Drc.check(true, false, false);
const d1 = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const v1 = (d1.violations || []).filter((v) => v.errorType === 'No Connection').map((v) => ({ o1: v.obj1Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, objKeys: v.obj1 ? Object.keys(v.obj1) : null, obj: v.obj1 ? JSON.parse(JSON.stringify(v.obj1, (k, x) => (x && typeof x === 'object' && x.primitiveType ? '[obj]' : x))) : null }));
await new Promise((r) => setTimeout(r, 1500));
const p2 = await eda.pcb_Drc.check(true, false, false);
const d2 = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const cnt2 = {};
for (const v of d2.violations || []) cnt2[v.errorType] = (cnt2[v.errorType] || 0) + 1;
return { before, rlErr, rlCount: rlList.length, sample, p1, p2, nc1: v1, cnt2 };
