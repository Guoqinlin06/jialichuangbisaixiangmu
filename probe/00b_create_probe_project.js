// 阶段1 · 运行时探针：建立临时工程 + 探测自动初始化文档状态
// 会话：CLI open --headless true 得到的独立无头会话，不碰用户工程。
const uuid = await eda.dmt_Project.createProject(
  'LCV探针临时工程', 'lcv-probe-tmp', undefined, undefined,
  '阶段1运行时探针专用，可删除', undefined, EDMT_ProjectFileFormat.EPRJ3
);
if (!uuid) throw new Error('createProject returned undefined');
const opened = await eda.dmt_Project.openProject(uuid);
if (opened === false) throw new Error('openProject returned false');
await eda.dmt_Project.waitForReady();
const info = await eda.dmt_Project.getCurrentProjectInfo();

// 探测默认文档初始化情况：PCB 图元 API 是否可用
const probe = {};
for (const [k, fn] of Object.entries({
  lines: () => eda.pcb_PrimitiveLine.getAllPrimitiveId(),
  vias: () => eda.pcb_PrimitiveVia.getAllPrimitiveId(),
  pours: () => eda.pcb_PrimitivePour.getAllPrimitiveId(),
  polylines: () => eda.pcb_PrimitivePolyline.getAllPrimitiveId(),
  components: () => eda.pcb_PrimitiveComponent.getAllPrimitiveId(),
  nets: () => eda.pcb_Net.getAllNetNames ? eda.pcb_Net.getAllNetNames() : Promise.resolve('no getAllNetNames')
})) {
  try { const v = await fn(); probe[k] = { ok: true, count: Array.isArray(v) ? v.length : v }; }
  catch (e) { probe[k] = { ok: false, error: String(e) }; }
}
return { uuid, info, probe };
