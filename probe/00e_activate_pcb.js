// 阶段1 · 运行时探针：激活 createProject 自动生成的 PCB1（不再显式建文档）
// 关键实测：本版 EDA 的 createProject 会自动建 Board/Schematic/PCB，树异步刷新；
// 必须 waitForReady 后再读 getCurrentProjectInfo，勿再显式 createSchematic/createPcb/createBoard。
await eda.dmt_Project.waitForReady();
const info = await eda.dmt_Project.getCurrentProjectInfo();
if (!info || !info.data || !info.data.length) throw new Error('project tree empty');
const board = info.data.find(b => b.itemType === 'Board' && b.pcb && b.pcb.uuid);
if (!board) throw new Error('no Board with pcb in project tree');
const pcbUuid = board.pcb.uuid;
const schUuid = board.schematic.uuid;

const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId);
const activated = await eda.dmt_EditorControl.activateDocument(tabId);

// 探测 PCB 图元 API 是否可用
const probe = {};
for (const [k, fn] of Object.entries({
  lines: () => eda.pcb_PrimitiveLine.getAllPrimitiveId(),
  vias: () => eda.pcb_PrimitiveVia.getAllPrimitiveId(),
  pours: () => eda.pcb_PrimitivePour.getAllPrimitiveId(),
  polylines: () => eda.pcb_PrimitivePolyline.getAllPrimitiveId(),
  components: () => eda.pcb_PrimitiveComponent.getAllPrimitiveId()
})) {
  try { const v = await fn(); probe[k] = { ok: true, count: Array.isArray(v) ? v.length : v }; }
  catch (e) { probe[k] = { ok: false, error: String(e) }; }
}
return { pcbUuid, schUuid, boardName: board.name, tabId, ready, activated, probe };
