// Lv.3 丝印微调：按截图复核结果调整间距（避免与焊盘/封装轮廓线贴边）
//  - D2 位号下移，避开 D2 焊盘下沿（y=653）
//  - C1 位号下移，移出 C1 封装轮廓线（y 523..588）
//  - 5V / 3V3 标注下移，避开 J1.1 / J2.1 焊盘上沿（y=187）
//  - 右侧 GND 左移，增大到板边间距（板边 x=984）
//  - 板名下移，增大到板边间距（板边 y=787）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1000));

const DES = { D2: [895, 600], C1: [393, 620] };
const compIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) || [];
const refById = {};
for (const id of compIds) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  refById[id] = c.getState_Designator();
}
const moved = [];
for (const id of (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || []) {
  const a = await eda.pcb_PrimitiveAttribute.get(id);
  if (!a || a.getState_Key() !== 'Designator') continue;
  const ref = refById[a.getState_ParentPrimitiveId()];
  if (!DES[ref]) continue;
  await eda.pcb_PrimitiveAttribute.modify(id, { x: DES[ref][0], y: DES[ref][1], rotation: 0, alignMode: 5 });
  moved.push({ ref, x: DES[ref][0], y: DES[ref][1] });
}

// 文本图元按内容定位（两处 GND 需按 x 区分）
const TXT = [
  ['5V',          150, 125],
  ['GND',          98, 385],
  ['3V3',         750, 125],
  ['GND',         880, 385],
  ['AMS1117-3.3', 200, 735],
];
const strings = (await eda.pcb_PrimitiveString.getAll()) || [];
const movedTxt = [];
for (const s of strings) {
  const text = s.getState_Text();
  const x = s.getState_X();
  const hit = TXT.find(([tt, tx, ty]) => tt === text && Math.abs(tx - x) < 60);
  if (!hit) continue;
  await eda.pcb_PrimitiveString.modify(s.getState_PrimitiveId(), { x: hit[1], y: hit[2] });
  movedTxt.push({ text, from: [Math.round(x), Math.round(s.getState_Y())], to: [hit[1], hit[2]] });
}
await new Promise((r) => setTimeout(r, 600));
await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 800));
return { moved, movedTxt, stringCount: strings.length };
