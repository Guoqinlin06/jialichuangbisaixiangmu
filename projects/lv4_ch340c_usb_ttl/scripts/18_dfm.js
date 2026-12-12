// Lv.3 DFM（可制造性）检查 —— 官方接口标注「仅私有化构建可用」，本环境若不可用如实记录
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 800));
const avail = await eda.pcb_Dfm.getDfmAvailability().catch((e) => ({ err: String(e) }));
const rules = await eda.pcb_Dfm.getDfmRules().catch((e) => ({ err: String(e) }));
const res = await eda.pcb_Dfm.checkDfm().catch((e) => ({ err: String(e) }));
return { avail, rules, res };
