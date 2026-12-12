// 试探 createNetClass 的 3 参数形态
const out = { tries: [] };
const T = async (label, fn) => {
  try { const r = await fn(); out.tries.push({ label, r: JSON.stringify(r === undefined ? 'undefined' : r).slice(0, 200) }); }
  catch (e) { out.tries.push({ label, err: String(e).slice(0, 200) }); }
};
await T("('A1','',0)", () => eda.pcb_Drc.createNetClass('A1', '', 0));
await T("('A2','')", () => eda.pcb_Drc.createNetClass('A2', ''));
await T("('A3',null,null)", () => eda.pcb_Drc.createNetClass('A3', null, null));
await T("({name:'A4'},null,null)", () => eda.pcb_Drc.createNetClass({ name: 'A4' }, null, null));
await T("('A5','#ff0000',0)", () => eda.pcb_Drc.createNetClass('A5', '#ff0000', 0));
await T("('A6','desc',1)", () => eda.pcb_Drc.createNetClass('A6', 'desc', 1));
out.classes = await eda.pcb_Drc.getAllNetClasses().catch((e) => String(e));
out.after = JSON.stringify(out.classes).slice(0, 600);
return out;
