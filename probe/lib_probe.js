// 只读探针：搜索立创商城器件，确认C编号/符号/封装可获取
const r = await eda.lib_Device.search('TYPE-C 16P');
return { ok: true, type: Array.isArray(r) ? 'array' : typeof r,
         count: Array.isArray(r) ? r.length : (r?.total ?? null),
         sample: JSON.stringify(r).slice(0, 1200) };
