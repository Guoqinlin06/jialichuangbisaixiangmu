// 真实 DRC 复验：调用 EDA checkDetailed，返回展平明细。
// 用法：lceda-pro invoke --session <id> --code-file probe/drc_check.js
// 注意：结果不完整时 checkDetailed 抛 INCOMPLETE_RESULT，视为检查失败（护栏不通过）。
try {
  const r = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
  return {
    ok: true,
    drc: {
      state: r && r.state,
      totalCount: r && r.totalCount,
      violations: (r && r.violations) || [],
      failedItems: (r && r.failedItems) || [],
    }
  };
} catch (e) {
  return { ok: false, error: String(e && e.stack || e) };
}
