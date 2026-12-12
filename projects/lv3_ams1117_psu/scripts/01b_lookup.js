// Lv.3 按C编号精确取料（立创商城常备料）
const sysLib = await eda.lib_LibrariesList.getSystemLibraryUuid();
const ids = [
  'C2891839', // AMS1117-3.3 SOT-223
  'C9900023345', // SS34 SMA
  'C15850', // 10uF 0805 16V X5R（候选）
  'C19704', // 22uF 0805 10V
  'C9900005314', // 红色LED 0603
  'C22775', // 330R 0603（候选）
  'C9900015265', // 2P排针 2.54
  'C1653', // 10uF 0805（候选）
  'C45783', // 22uF 0805（候选）
];
const res = await eda.lib_Device.getByLcscIds(ids.join(','), sysLib, false);
const list = Array.isArray(res) ? res : (res && res.value) || [];
return {
  sysLib,
  raw: typeof res,
  count: list.length,
  items: list.map((x) => ({
    name: x.name,
    c: x.supplierId,
    sym: x.symbolName,
    fp: x.footprintName,
    uuid: x.uuid || x.libraryUuid || null,
  })),
  missing: ids.filter((i) => !list.some((x) => x.supplierId === i)),
};
