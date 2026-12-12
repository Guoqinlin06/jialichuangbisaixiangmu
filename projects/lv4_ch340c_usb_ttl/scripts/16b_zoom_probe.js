// 探测视图缩放 / 适应板框类接口
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const names = ['zoomToBoard', 'zoomFit', 'fitToBoard', 'zoomToFit', 'setZoom', 'getZoom', 'zoomIn', 'zoomOut',
  'zoomToSelection', 'zoomToRect', 'centerOn', 'setViewport', 'refresh', 'updateCanvas', 'redraw', 'refreshCanvas',
  'zoomToAll', 'fitBoard', 'zoomToPoint'];
const out = { pcb: {}, ctl: {}, dmt: {} };
for (const n of names) {
  out.pcb[n] = typeof eda.pcb_Document[n];
  out.ctl[n] = typeof eda.dmt_EditorControl[n];
}
try { out.dmtKeys = Object.keys(eda.dmt_EditorControl).slice(0, 60); } catch (e) { out.err = String(e); }
// 试调用
const T = async (n) => { try { const r = await eda.pcb_Document[n](); return { n, r: JSON.stringify(r === undefined ? 'undef' : r).slice(0, 60) }; } catch (e) { return { n, err: String(e).slice(0, 80) }; } };
out.calls = [];
for (const n of ['zoomToBoard', 'zoomFit', 'fitToBoard', 'zoomToAll', 'fitBoard']) {
  if (typeof eda.pcb_Document[n] === 'function') out.calls.push(await T(n));
}
return out;
