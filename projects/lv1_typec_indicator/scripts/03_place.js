// Lv.1 放置器件到原理图
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const LIB = '0819f05c4eef4c71ace90d822a990e87';
// [位号, 器件name, x, y, rotation] —— 分区：左电源入口，中保护，右指示
const parts = [
  ['J1', 'TYPE-C-TOP',                    120, 240, 0],   // Type-C 母座
  ['R1', 'RMC06035.1K5%N',                280, 160, 90],  // CC1 下拉 5.1k
  ['R2', 'RMC06035.1K5%N',                280, 320, 90],  // CC2 下拉 5.1k
  ['F1', 'PPTC0.5A/24V 自恢复保险丝-0603', 420, 240, 0],  // 自恢复保险丝
  ['D1', '红色LED',                       620, 200, 0],   // 电源指示 LED
  ['R3', 'AECR0603F330RK9',               620, 320, 90],  // LED 限流 330R
];
const placed = [];
for (const [ref, name, x, y, rotation] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...ctx, libraryUuid: LIB, name, x, y, designator: ref, rotation, mirror: false });
  placed.push({ ref, name, ok: !!r?.ok, id: r?.value?.primitiveId || null, err: r?.error || null });
}
return { ctx, placed };
