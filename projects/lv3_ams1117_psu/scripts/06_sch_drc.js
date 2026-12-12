// Lv.3 原理图 ERC 检查（详细模式）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.schematic.page[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await eda.sch_Document.waitForAllDocsConsistent();
await new Promise((r) => setTimeout(r, 1500));
const violations = await eda.sch_Drc.check(true, false, true);
const passed = await eda.sch_Drc.check(true, false, false);
const list = Array.isArray(violations) ? violations : [];
const byType = {};
for (const v of list) {
  const k = `${v.type || '?'} / ${v.ruleName || v.rule || v.name || '?'}`;
  byType[k] = (byType[k] || 0) + 1;
}
return {
  passed,
  violationCount: list.length,
  byType,
  detail: list.slice(0, 30).map((v) => ({
    type: v.type, rule: v.ruleName || v.rule || v.name,
    msg: v.message || v.description || v.text,
    pos: v.position || v.pos || null,
    raw: JSON.stringify(v).slice(0, 400),
  })),
};
