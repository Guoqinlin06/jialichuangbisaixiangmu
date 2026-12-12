// Lv.4 原理图定稿：清空 → 横放布局（拉开水平间距）→ 重放标签（side=left 用 rot180，其余 rot0）→ ERC
// 机制结论（本工程两轮实测）：
//   addNetLabel 会沿引脚 side 反方向生成隐式短导线；rotation=180 时锚点还会左移一个文字宽度。
//   因此 side=left 的引脚必须用 rot180（否则标签向右压在符号本体上），且其左侧必须留出空白，
//   否则锚点左移会粘连左侧相邻引脚，报「网络名冲突：…与已连接导线组不一致」。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };

const tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise((r) => setTimeout(r, 800));

// 1) 清空全部网络标签导线
const delBefore = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;
for (const id of ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [])) {
  await eda.sch_PrimitiveWire.delete(id);
}
await new Promise((r) => setTimeout(r, 1200));
const delAfter = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;

// 2) 器件索引
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const byRef = {};
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  if (c?.value?.designator) byRef[c.value.designator] = id;
}

// 3) 横放布局：同类器件水平间距 ≥ 150mil，保证 rot180 标签的锚点左移不粘连
const layout = [
  ['J1', 150, 400, 0],
  ['R1', 150, 200, 0],
  ['R2', 400, 200, 0],
  ['C3', 600, 200, 0],
  ['D1', 400, 400, 0],
  ['U1', 700, 400, 0],
  ['C1', 400, 550, 0],
  ['C4', 700, 550, 0],
  ['U2', 850, 700, 0],
  ['C2', 900, 550, 0],
  ['JP1', 1100, 700, 0],
  ['JP2', 1100, 550, 0],
  ['J2', 1300, 400, 0],
  ['R3', 700, 250, 0],
  ['D2', 900, 250, 0],
  ['R4', 700, 120, 0],
  ['D3', 900, 120, 0],
];
const movedFail = [];
for (const [ref, x, y, rot] of layout) {
  const r = await eda.sch_SourcePrimitiveComponent.update({ ...ctx, primitiveId: byRef[ref], x, y, rotation: rot });
  if (r?.ok === false) movedFail.push({ ref, err: r.error });
}
await new Promise((r) => setTimeout(r, 1500));

// 4) 重读引脚
const idx = {};
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const ref = c?.value?.designator;
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  idx[ref] = { id, pins: {} };
  for (const q of (g?.value || [])) {
    idx[ref].pins[String(q.pinNumber)] = { x: q.x, y: q.y, side: q.side, name: q.pinName, pinId: q.pinId };
  }
}

// 5) 重放标签
const nets = [
  ['VBUS_5V', [['J1', 'A4B9'], ['J1', 'B4A9'], ['D1', '5'], ['C1', '1'], ['U2', '1'], ['U2', '3'], ['JP1', '1'], ['J2', '6']]],
  ['USB_DP', [['J1', 'A6'], ['J1', 'B6'], ['D1', '1'], ['D1', '6'], ['U1', '5']]],
  ['USB_DN', [['J1', 'A7'], ['J1', 'B7'], ['D1', '3'], ['D1', '4'], ['U1', '6']]],
  ['CC1', [['J1', 'A5'], ['R1', '1']]],
  ['CC2', [['J1', 'B5'], ['R2', '1']]],
  ['VCC_CH340', [['JP1', '2'], ['U1', '16'], ['C4', '1'], ['JP2', '2'], ['J2', '2'], ['D2', '1'], ['D3', '2']]],
  ['V3', [['U1', '4'], ['C3', '1'], ['JP2', '1']]],
  ['3V3', [['U2', '5'], ['C2', '1'], ['JP1', '3'], ['J2', '5']]],
  ['TXD', [['U1', '2'], ['R3', '1'], ['J2', '3']]],
  ['RXD', [['U1', '3'], ['R4', '1'], ['J2', '4']]],
  ['LED_TX', [['R3', '2'], ['D2', '2']]],
  ['LED_RX', [['R4', '2'], ['D3', '1']]],
  ['GND', [['J1', 'A1B12'], ['J1', 'B1A12'], ['J1', '20'], ['J1', '19'], ['J1', '18'], ['J1', '17'],
           ['D1', '2'], ['C1', '2'], ['C3', '2'], ['C4', '2'], ['C2', '2'],
           ['U1', '1'], ['U1', '15'], ['U2', '2'], ['R1', '2'], ['R2', '2'], ['J2', '1']]],
];
let added = 0;
const errors = [];
for (const [net, pts] of nets) {
  for (const [dev, pk] of pts) {
    const q = idx[dev] && idx[dev].pins[String(pk)];
    if (!q) { errors.push({ net, dev, pk, err: 'pin not found' }); continue; }
    const rot = q.side === 'left' ? 180 : 0;
    const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net, x: q.x, y: q.y, rotation: rot, mirror: false });
    if (r && r.ok === false) errors.push({ net, dev, pk, err: r.error });
    else added++;
  }
}

// 6) 重设 NC
const ncList = [['U1', '7'], ['U1', '8'], ['U1', '9'], ['U1', '10'], ['U1', '11'], ['U1', '12'], ['U1', '13'], ['U1', '14'], ['U2', '4'], ['J1', 'B8'], ['J1', 'A8']];
let ncOk = 0;
for (const [dev, pk] of ncList) {
  const q = idx[dev] && idx[dev].pins[String(pk)];
  if (!q) continue;
  const r = await eda.sch_SourcePin.setNoConnect({ ...ctx, primitiveId: idx[dev].id, pinId: q.pinId, noConnect: true });
  if (r?.ok !== false) ncOk++;
}

// 7) ERC
await eda.sch_Document.save();
await new Promise((r) => setTimeout(r, 1000));
const erc = await eda.sch_Drc.check(true, false, true);
const ercList = Array.isArray(erc) ? erc : [];
const byType = {};
for (const e of ercList) byType[e.type] = (byType[e.type] || 0) + 1;

return { delBefore, delAfter, movedFail, added, errors, ncOk, ercIsArray: Array.isArray(erc), ercCount: ercList.length, byType, ercList: ercList.slice(0, 30) };
