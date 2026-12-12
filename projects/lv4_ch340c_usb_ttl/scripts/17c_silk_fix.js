// 丝印位置修正（依据 17b 几何自检结果）
//   JP1 说明左移避 3V3 引脚标；JP2 说明下移避 JP2 焊盘；
//   5V 挪进 JP1.3 与 J2.6 之间 49mil 窄缝；TX 左移避 C3；USB 标注改短并避开 Type-C 焊盘
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const SILK = 3;
const log = { modify: { ok: [], fail: [] } };
const ids = (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || [];
const byText = {};
for (const id of ids) {
  const s = await eda.pcb_PrimitiveString.get(id).catch(() => null);
  if (!s) continue;
  byText[s.getState_Text()] = id;
}
const MOVES = [
  ['JP1  1-2=5V  2-3=3V3', 980, 545],
  ['JP2  OPEN=5V SHORT=3V3', 1090, 48],
  ['5V', 1256, 624],
  ['TX', 745, 158],
];
for (const [txt, x, y] of MOVES) {
  const id = byText[txt];
  if (!id) { log.modify.fail.push({ txt, why: 'not found' }); continue; }
  try { await eda.pcb_PrimitiveString.modify(id, { x, y }); log.modify.ok.push({ txt, x, y }); }
  catch (e) { log.modify.fail.push({ txt, err: String(e).slice(0, 120) }); }
}
// USB 标注改短并移位
if (byText['USB D+/D-']) {
  await eda.pcb_PrimitiveString.delete(byText['USB D+/D-']).catch((e) => { log.delErr = String(e).slice(0, 120); });
}
const r = await eda.pcb_PrimitiveString.create(SILK, 390, 300, 'D+/D-', 'default', 26, 4, 3, 0, false, 0, false, false).catch((e) => ({ err: String(e) }));
log.recreated = !!(r && r.getState_PrimitiveId);
await eda.pcb_Document.save();
await new Promise((res) => setTimeout(res, 1000));
return log;
