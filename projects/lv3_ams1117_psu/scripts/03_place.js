// Lv.3 放置器件到原理图
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const LIB = '0819f05c4eef4c71ace90d822a990e87';
// [位号, 器件name, x, y, rotation] —— 左：5V输入+防反接；中：LDO；右：3.3V输出+指示
// 选料原则：优先立创基础库料（Basic Part）
//   U1 AMS1117-3.3  C6186    Basic Part
//   C1 10uF/25V/0805 C15850   Basic Part（替换原 Extended 料 C9900012828）
//   C2 22uF/10V/0805 C45783   Basic Part（替换原 Extended 料 C19704）
//   R1 330R/0603     C23138   Basic Part（替换原 Extended 料 C328355）
//   D1/D2/J1/J2 无基础库料可选，保留 Extended Part
const parts = [
  ['J1', '2P2.54单排针',              80,  300, 0],   // 5V 输入
  ['D1', 'SS34-SMA',                  230, 300, 0],   // 防反接肖特基
  ['C1', 'CL21A106KAYNNNE_C15850',    380, 420, 0],   // 输入 10uF（基础库料）
  ['U1', 'AMS1117-3.3_C6186',         520, 300, 0],   // LDO
  ['C2', 'CL21A226MAQNNNE',           680, 420, 0],   // 输出 22uF（基础库料）
  ['J2', '2P2.54单排针',              860, 300, 0],   // 3.3V 输出
  ['R1', '0603WAF3300T5E',            760, 160, 90],  // 指示灯限流（基础库料）
  ['D2', '红色LED',                   900, 160, 0],   // 3.3V 电源指示
];

// 注意：sch_PrimitiveAttribute.delete 是空操作，删除器件不会连带清掉其网络标签，
//       会留下指向已删引脚的孤立标签并导致 ERC 失败 —— 因此本工程采用"新建工程"而非"清空重放"。
const placed = [];
for (const [ref, name, x, y, rotation] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...ctx, libraryUuid: LIB, name, x, y, designator: ref, rotation, mirror: false });
  placed.push({ ref, name, ok: !!r?.ok, id: r?.value?.primitiveId || null, err: r?.error || null });
}
return { ctx, placed };
