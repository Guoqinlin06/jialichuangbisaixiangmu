// 阶段1 · 运行时探针前置：只读上下文探测
// 用途：确认当前会话是否已有工程/PCB 文档，决定临时工程创建策略。
// 只读，不做任何写操作。
const env = {
  isClient: eda.sys_Environment.isClient(),
  halfOffline: eda.sys_Environment.isHalfOfflineMode(),
  version: eda.sys_Environment.getEditorCurrentVersion(),
  projectsPaths: eda.sys_FileSystem.getProjectsPaths()
};
let info = null;
let infoError = null;
try {
  info = await eda.dmt_Project.getCurrentProjectInfo();
} catch (e) {
  infoError = String(e);
}
return { ok: true, env, info, infoError };
