// 丝印微调第二轮：JP1 说明上移 7mil 拉开与 U1 焊盘；TX 右移避 R4
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const ids = (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || [];
const byText = {};
for (const id of ids) { const s = await eda.pcb_PrimitiveString.get(id).catch(() => null); if (s) byText[s.getState_Text()] = id; }
const MOVES = [['JP1  1-2=5V  2-3=3V3', 980, 552], ['TX', 760, 158]];
const ok = [];
for (const [txt, x, y] of MOVES) { const id = byText[txt]; if (!id) continue; await eda.pcb_PrimitiveString.modify(id, { x, y }); ok.push({ txt, x, y }); }
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
return ok;
