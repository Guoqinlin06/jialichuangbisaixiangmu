// Lv.4 原理图最终重建：删标签 → 删器件 → 按最终坐标重新 add → 重放标签 → ERC
// 原因：sch_SourcePrimitiveComponent.update 只改 x/y 会破坏器件与工程库的 Device/Footprint 绑定，
//       导致 ERC 报 17×MISSDEVICE + 17×MISSFOOTPRINT。add 放置的器件绑定正常（Lv.3 已验证）。
//       另外原布局 J2 落在图页外，触发 OBJECTOUTSIDESHEET 警告，本次全部压回页面内。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const LIB = '0819f05c4eef4c71ace90d822a990e87';

const tab = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise((r) => setTimeout(r, 800));

// 1) 删标签
const wBefore = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;
for (const id of ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [])) await eda.sch_PrimitiveWire.delete(id);
await new Promise((r) => setTimeout(r, 1200));
const wAfter = ((await eda.sch_PrimitiveWire.getAllPrimitiveId()) || []).length;

// 2) 删器件
const cBefore = ((await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || []).length;
for (const id of ((await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || [])) {
  await eda.sch_SourcePrimitiveComponent.remove({ ...ctx, primitiveId: id });
}
await new Promise((r) => setTimeout(r, 1500));
const cAfter = ((await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || []).length;

// 3) 重新放置（坐标全部在页面内，同类器件水平间距 ≥ 150mil）
const parts = [
  ['J1', 'Type-C-TOP', 120, 300, 0],
  ['D1', 'USBLC6-2SC6', 300, 320, 0],
  ['U1', 'CH340C', 560, 320, 0],
  ['U2', 'ME6211C33M5G-N', 640, 620, 0],
  ['C1', 'CL21A106KAYNNNE_C15850', 300, 470, 0],
  ['C4', 'CC0603KRX7R9BB104', 520, 470, 0],
  ['C3', 'CC0603KRX7R9BB104', 480, 160, 0],
  ['C2', 'CL21A106KAYNNNE_C15850', 640, 470, 0],
  ['R1', '0603WAF5101T5E', 140, 160, 0],
  ['R2', '0603WAF5101T5E', 320, 160, 0],
  ['R3', '0603WAF4700T5E', 480, 200, 0],
  ['R4', '0603WAF4700T5E', 480, 90, 0],
  ['D2', 'KT-0603R', 680, 200, 0],
  ['D3', '19-217/GHC-YR1S2/3T', 660, 90, 0],
  ['JP1', 'PZ254V-11-03P', 880, 620, 0],
  ['JP2', 'PZ254V-11-02P', 880, 470, 0],
  ['J2', 'PZ254V-11-06P', 880, 300, 0],
];
const addFail = [];
for (const [ref, name, x, y, rotation] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...ctx, libraryUuid: LIB, name, x, y, designator: ref, rotation, mirror: false });
  if (!r?.ok) addFail.push({ ref, err: r?.error });
}
await new Promise((r) => setTimeout(r, 2000));

// 4) 重读引脚
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);
const idx = {};
const pinDump = {};
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const ref = c?.value?.designator;
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  idx[ref] = { id, pins: {} };
  for (const q of (g?.value || [])) idx[ref].pins[String(q.pinNumber)] = { x: q.x, y: q.y, side: q.side, pinId: q.pinId };
  pinDump[ref] = Object.entries(idx[ref].pins).map(([k, v]) => `${k}(${v.x},${v.y},${v.side})`).join(' ');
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

// 6) NC
const ncList = [['U1', '7'], ['U1', '8'], ['U1', '9'], ['U1', '10'], ['U1', '11'], ['U1', '12'], ['U1', '13'], ['U1', '14'], ['U2', '4'], ['J1', 'B8'], ['J1', 'A8']];
let ncOk = 0;
for (const [dev, pk] of ncList) {
  const q = idx[dev] && idx[dev].pins[String(pk)];
  if (!q) continue;
  const r = await eda.sch_SourcePin.setNoConnect({ ...ctx, primitiveId: idx[dev].id, pinId: q.pinId, noConnect: true });
  if (r?.ok !== false) ncOk++;
}

// 7) 保存 + ERC
await eda.sch_Document.save();
await eda.sch_Document.waitForAllDocsConsistent();
await new Promise((r) => setTimeout(r, 1500));
const erc = await eda.sch_Drc.check(true, false, true);
const list = Array.isArray(erc) ? erc : [];
const types = {};
for (const e of list) types[e.rule] = (types[e.rule] || 0) + 1;
return { wBefore, wAfter, cBefore, cAfter, addFail, added, errors, ncOk, pinDump, ercTotal: list.length, types, ercList: list.slice(0, 12) };
