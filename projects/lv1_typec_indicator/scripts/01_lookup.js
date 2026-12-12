// Lv.1 器件检索：按C编号精确取料（全部立创商城常备料）
const sysLib = await eda.lib_LibrariesList.getSystemLibraryUuid();
// 候选C编号：Type-C母座 / 5.1k电阻0603 / 330R电阻0603 / 自恢复保险丝0.5A / LED0603
const ids = ['C9900004366','C25905','C25804','C21190','C2286','C318135','C14663'];
const res = await eda.lib_Device.getByLcscIds(ids.join(','), sysLib, false);
return { sysLib, res };
