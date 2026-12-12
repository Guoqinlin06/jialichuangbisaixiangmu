// Lv.4 丝印整理
//   1) 17 个位号统一 0° 正放、居中，并按无铜/无焊盘区重排
//   2) 接口方向标注：TXD OUT / RXD IN（板侧方向无歧义）+ 每脚功能
//   3) 跳线档位：JP1 1-2=5V / 2-3=3V3；JP2 开路=5V / 短接=V3→VCC=3V3
//   4) 板名 CH340C USB-TTL，差分对走廊标注 D+/D-，灯位 TX/RX
// 板框：x 20..1398 / y 20..729（1378×709 mil = 35×18mm），Y 向上为正
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 800));
}

// ---------- 1. 位号重排 ----------
const DES = {
  J1: [150, 662], J2: [1240, 682], U1: [780, 385], U2: [620, 552],
  D1: [530, 455], D2: [780, 62], D3: [900, 62],
  C1: [420, 648], C2: [748, 648], C3: [930, 175], C4: [565, 648],
  R1: [279, 62], R2: [429, 62], R3: [620, 175], R4: [740, 175],
  JP1: [900, 660], JP2: [1080, 172],
};
const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const refById = {};
for (const id of compIds) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  if (c) refById[id] = c.getState_Designator();
}
const attrIds = (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || [];
const moved = [], miss = [];
for (const id of attrIds) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a) continue;
  let key = null;
  try { key = a.getState_Key(); } catch (e) { key = null; }
  const ref = refById[a.getState_ParentPrimitiveId()];
  const tgt = ref ? DES[ref] : null;
  if (!tgt) { if (ref && !miss.includes(ref)) miss.push(ref); continue; }
  const isDes = key ? key === 'Designator' : Object.prototype.hasOwnProperty.call(DES, String(a.getState_Text && a.getState_Text()));
  if (!isDes) continue;
  await eda.pcb_PrimitiveAttribute.modify(id, { x: tgt[0], y: tgt[1], rotation: 0, alignMode: 5 });
  moved.push({ ref, x: tgt[0], y: tgt[1] });
}
await new Promise((r) => setTimeout(r, 600));

// ---------- 2. 丝印文字 ----------
const SILK = 3;
const labels = [
  ['CH340C USB-TTL', 330, 672, 36, 5],
  ['JP1  1-2=5V  2-3=3V3', 1082, 575, 26, 4],
  ['JP2  OPEN=5V SHORT=3V3', 1090, 55, 24, 4],
  ['TXD OUT', 1215, 324, 22, 4],
  ['RXD IN', 1215, 424, 22, 4],
  ['5V', 1215, 624, 22, 4],
  ['3V3', 1215, 524, 22, 4],
  ['VCC', 1215, 224, 22, 4],
  ['GND', 1215, 124, 22, 4],
  ['TX', 780, 158, 26, 4],
  ['RX', 900, 158, 26, 4],
  ['USB D+/D-', 390, 305, 26, 4],
];
const created = [];
for (const [text, x, y, fs, lw] of labels) {
  const r = await eda.pcb_PrimitiveString.create(SILK, x, y, text, 'default', fs, lw, 3, 0, false, 0, false, false)
    .catch((e) => ({ err: String(e) }));
  created.push({ text, ok: !!(r && r.getState_PrimitiveId), id: r && r.getState_PrimitiveId ? r.getState_PrimitiveId() : (r && r.err) || 'fail' });
  await new Promise((r2) => setTimeout(r2, 250));
}
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1200));
const det = await eda.pcb_Drc.checkDetailed().catch(() => ({}));
const vios = (det.violations || []).map((v) => ({ type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, pos: v.position ? [+v.position.x.toFixed(1), +v.position.y.toFixed(1)] : null, min: v.minDistance }));
return { moved: moved.length, missRef: miss, created, vioCount: vios.length, vios };
