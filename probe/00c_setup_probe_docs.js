// 阶段1 · 运行时探针：为临时工程补全文档并激活 PCB
// 前置：临时工程已 createProject + openProject，但 data:[]（本版未自动初始化文档）
// 写法复用 music-player/scripts/01_create_project.js（实测跑通）
const p = await eda.dmt_Project.getCurrentProjectInfo();
if (!p || !p.uuid) throw new Error('no current project; open probe project first');

const schUuid = await eda.dmt_Schematic.createSchematic();
if (!schUuid) throw new Error('createSchematic returned undefined');
const pageUuid = await eda.dmt_Schematic.createSchematicPage(schUuid);
if (!pageUuid) throw new Error('createSchematicPage returned undefined');
const pcbUuid = await eda.dmt_Pcb.createPcb();
if (!pcbUuid) throw new Error('createPcb returned undefined');
const boardName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
if (!boardName) throw new Error('createBoard returned undefined');

await eda.dmt_Project.waitForReady();

// 打开并激活 PCB 文档（复用 09d_import_with_activate.js 实测写法）
const tabId = await eda.dmt_EditorControl.openDocument(pcbUuid);
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tabId);
const activated = await eda.dmt_EditorControl.activateDocument(tabId);

// 探测 PCB 图元 API 是否在激活后可用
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

const info = await eda.dmt_Project.getCurrentProjectInfo();
return { projectUuid: p.uuid, schUuid, pageUuid, pcbUuid, boardName, tabId, ready, activated, probe, info };
