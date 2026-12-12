// 丝印终稿：统一线宽 ≥5mil(0.127mm)，功能标注字号提到 24~28mil(0.61~0.71mm)
// 依据：嘉立创丝印工艺 最小线宽 0.15mm / 字符高度建议 ≥0.8mm，本板空间受限处取 0.61mm
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const SILK = 3;
const TABLE = [
  ['CH340C USB-TTL', 330, 672, 36, 6],
  ['JP1  1-2=5V  2-3=3V3', 950, 552, 26, 5],
  ['JP2  OPEN=5V SHORT=3V3', 1090, 48, 24, 5],
  ['TXD OUT', 1180, 324, 28, 5],
  ['RXD IN', 1180, 424, 28, 5],
  ['5V', 1256, 624, 24, 5],
  ['3V3', 1180, 524, 28, 5],
  ['VCC', 1180, 224, 28, 5],
  ['GND', 1180, 124, 28, 5],
  ['TX', 745, 158, 26, 5],
  ['RX', 900, 158, 26, 5],
  ['D+/D-', 390, 300, 26, 5],
];
const want = new Set(TABLE.map((r) => r[0]));
const del = [];
for (const id of (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || []) {
  const s = await eda.pcb_PrimitiveString.get(id).catch(() => null);
  if (!s || s.getState_Layer() !== SILK) continue;
  if (!want.has(s.getState_Text())) continue;
  await eda.pcb_PrimitiveString.delete(id);
  del.push(s.getState_Text());
}
const made = [];
for (const [text, x, y, fs, lw] of TABLE) {
  const r = await eda.pcb_PrimitiveString.create(SILK, x, y, text, 'default', fs, lw, 3, 0, false, 0, false, false).catch((e) => null);
  made.push({ text, ok: !!(r && r.getState_PrimitiveId) });
  await new Promise((res) => setTimeout(res, 200));
}
// J1 位号左移 10mil，避板名首字
const attrIds = (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || [];
const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const refById = {};
for (const id of compIds) { const c = await eda.pcb_PrimitiveComponent.get(id); if (c) refById[id] = c.getState_Designator(); }
for (const id of attrIds) {
  const a = await eda.pcb_PrimitiveAttribute.get(id).catch(() => null);
  if (!a) continue;
  let key = null; try { key = a.getState_Key(); } catch (e) { }
  if (key !== 'Designator') continue;
  if (refById[a.getState_ParentPrimitiveId()] === 'J1') await eda.pcb_PrimitiveAttribute.modify(id, { x: 140, y: 662, rotation: 0, alignMode: 5 });
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1000));
return { deleted: del.length, made };
