// GND 标注右移到 J2.1 与 JP2.2 之间的空档（两侧各 ≥20mil）
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
for (const id of (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || []) {
  const s = await eda.pcb_PrimitiveString.get(id).catch(() => null);
  if (!s || s.getState_Layer() !== 3 || s.getState_Text() !== 'GND') continue;
  await eda.pcb_PrimitiveString.modify(id, { x: 1215, y: 124 });
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
return 'ok';
