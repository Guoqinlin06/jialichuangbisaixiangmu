// 只读：探测临时工程当前文档状态（createBoard 失败后避免重复创建）
const info = await eda.dmt_Project.getCurrentProjectInfo();
return { info };
