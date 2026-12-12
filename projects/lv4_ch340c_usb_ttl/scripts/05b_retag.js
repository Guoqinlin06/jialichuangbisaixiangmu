// Lv.4 原理图重整：清空全部网络标签 → 无源器件竖放 → 重放标签（统一 rotation 0）
// 教训（本工程实测）：网络标签 rotation=180 时锚点会左移一个文字宽度，会粘连左侧相邻引脚，
//   造成「网络名冲突：目标名称 GND 与已连接导线组不一致」。Lv.3 全程 rotation=0 未出问题。
// 因此本工程统一 rotation=0，并让所有 2 脚无源器件竖放，使标签水平延伸方向互不遮挡。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const schematicName = board.schematic.name;
const pageName = board.schematic.page[0].name;
const ctx = { projectId: p.uuid, schematicName, pageName };

// 1) 打开原理图页并激活
const tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise((r) => setTimeout(r, 800));

// 2) 清空全部导线（每个网络标签都挂在一条导线上，删导线连带删标签）
const delBefore = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;
const wireIds = (await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [];
let delOk = 0;
for (const id of wireIds) {
  const ok = await eda.sch_PrimitiveWire.delete(id);
  if (ok) delOk++;
}
await new Promise((r) => setTimeout(r, 1200));
const delAfter = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;

// 3) 器件索引
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const byRef = {};
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  if (c?.value?.designator) byRef[c.value.designator] = { id, x: c.value.x, y: c.value.y, rot: c.value.rotation };
}

// 4) 重新布局：无源器件竖放（rotation 90），IC/连接器保持 0
const layout = [
  ['J1', 120, 300, 0],
  ['D1', 300, 300, 0],
  ['U1', 520, 300, 0],
  ['U2', 760, 520, 0],
  ['JP1', 960, 560, 0],
  ['JP2', 960, 440, 0],
  ['J2', 1100, 300, 0],
  ['C1', 300, 480, 90],
  ['C4', 520, 500, 90],
  ['C3', 300, 180, 90],
  ['C2', 760, 380, 90],
  ['R1', 140, 150, 90],
  ['R2', 240, 150, 90],
  ['R3', 520, 150, 90],
  ['R4', 520, 60, 90],
  ['D2', 650, 150, 90],
  ['D3', 650, 60, 90],
];
const moved = [];
for (const [ref, x, y, rot] of layout) {
  const q = byRef[ref];
  if (!q) { moved.push({ ref, ok: false, err: 'not found' }); continue; }
  const r = await eda.sch_SourcePrimitiveComponent.update({ ...ctx, primitiveId: q.id, x, y, rotation: rot });
  moved.push({ ref, ok: r?.ok !== false, err: r?.error || null });
}
await new Promise((r) => setTimeout(r, 1500));

// 5) 重读引脚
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
const pinDump = {};
for (const ref of Object.keys(idx)) {
  pinDump[ref] = Object.entries(idx[ref].pins).map(([k, v]) => `${k}:${v.name}(${v.x},${v.y})`).join(' ');
}

// 6) 重放网络标签（统一 rotation 0）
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
    const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net, x: q.x, y: q.y, rotation: 0, mirror: false });
    if (r && r.ok === false) errors.push({ net, dev, pk, err: r.error });
    else added++;
  }
}

// 7) 重新设 NC（器件移动后 pinId 不变，但保险起见重设一次）
const ncList = [['U1', '7'], ['U1', '8'], ['U1', '9'], ['U1', '10'], ['U1', '11'], ['U1', '12'], ['U1', '13'], ['U1', '14'], ['U2', '4'], ['J1', 'B8'], ['J1', 'A8']];
let ncOk = 0;
for (const [dev, pk] of ncList) {
  const q = idx[dev] && idx[dev].pins[String(pk)];
  if (!q) continue;
  const r = await eda.sch_SourcePin.setNoConnect({ ...ctx, primitiveId: idx[dev].id, pinId: q.pinId, noConnect: true });
  if (r?.ok !== false) ncOk++;
}

return { delBefore, delOk, delAfter, moved: moved.filter((m) => !m.ok), added, errors, ncOk, pinDump };
