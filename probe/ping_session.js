// 只读探针：确认脚本通道可用
const info = await eda.dmt_Project.getCurrentProjectInfo();
return { ok: true, name: info?.friendlyName || info?.name || null, keys: Object.keys(info || {}).slice(0, 10) };
