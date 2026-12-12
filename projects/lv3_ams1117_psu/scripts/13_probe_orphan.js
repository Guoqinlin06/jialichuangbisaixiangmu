// Lv.3 修复：定位并删除孤立网络标签（删除器件后残留的导线/标签）
// 背景：sch_PrimitiveAttribute.delete 是空操作（官方文档：属性图元不支持删除），
//       但每个网络标签都是某条导线（Wire）图元的子图元，删除导线应可连带清除标签。
// 判定孤立导线：导线端点不落在任何现存器件引脚上。
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };

const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1200));

// 1) 现存器件引脚坐标集合
const compIds = (await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true)) || [];
const pinSet = new Map(); // "x,y" -> "REF.pin"
const comps = [];
for (const id of compIds) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const des = c?.value?.designator || '?';
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  const pins = (g?.value || []).map((x) => ({ num: x.pinNumber, name: x.pinName, x: x.x, y: x.y }));
  comps.push({ des, pins });
  for (const q of pins) pinSet.set(`${q.x},${q.y}`, `${des}.${q.num}`);
}

// 2) 全部导线
const wireIds = (await eda.sch_PrimitiveWire.getAllPrimitiveId()) || [];
const wires = [];
for (const id of wireIds) {
  const w = await eda.sch_PrimitiveWire.get(id);
  const line = w?.getState_Line ? w.getState_Line() : null;
  const net = w?.getState_Net ? w.getState_Net() : null;
  wires.push({ id, line, net });
}

// 3) 全部属性（网络标签）
const attrIds = (await eda.sch_PrimitiveAttribute.getAllPrimitiveId()) || [];
const attrs = [];
for (const id of attrIds) {
  const a = await eda.sch_PrimitiveAttribute.get(id);
  attrs.push({
    id,
    type: a?.getState_AttributeType ? a.getState_AttributeType() : null,
    net: a?.getState_Net ? a.getState_Net() : null,
    parent: a?.getState_ParentPrimitiveId ? a.getState_ParentPrimitiveId() : null,
    x: a?.getState_X ? a.getState_X() : null,
    y: a?.getState_Y ? a.getState_Y() : null,
  });
}

// 4) 找出端点不在引脚上的导线（孤立）
const orphans = [];
for (const w of wires) {
  if (!w.line || w.line.length < 4) continue;
  const onPin = pinSet.has(`${w.line[0]},${w.line[1]}`) || pinSet.has(`${w.line[2]},${w.line[3]}`);
  if (!onPin) orphans.push(w);
}

return {
  compCount: comps.length,
  comps: comps.map((c) => ({ des: c.des, pinCount: c.pins.length })),
  wireCount: wires.length,
  attrCount: attrs.length,
  orphanWireCount: orphans.length,
  orphans,
  attrSample: attrs.slice(0, 4),
  orphanAttrs: attrs.filter((a) => orphans.some((o) => o.id === a.parent)),
};
