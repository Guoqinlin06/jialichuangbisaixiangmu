// 阶段1 · 探针：铜皮 create → rebuild → delete 运行时实测
// 前置：PCB 已激活。先探测网络，若有网络用之；否则尝试空串/GND。
const out = { ok: true, checks: {} };
const ok = (v) => !!(v && v.ok !== false && v !== undefined && v !== null);
const fail = (name, e) => { out.ok = false; out.checks[name] = { pass: false, error: String(e && e.stack || e) }; };

// 1. 读网络列表
let netName = '';
try {
  const names = await eda.pcb_Net.getAllNetsName();
  out.checks.nets = { pass: Array.isArray(names), count: Array.isArray(names) ? names.length : null, sample: Array.isArray(names) ? names.slice(0, 5) : names };
  if (Array.isArray(names) && names.length) netName = names[0];
} catch (e) { fail('nets', e); }

// 2. 构造矩形覆铜轮廓（位置参数签名）
let pourId = null;
try {
  const polygon = eda.pcb_MathPolygon.createPolygon(['R', 4000, 4000, 500, 300, 0, 0]);
  // create(net, layer, complexPolygon, pourFillMethod, preserveSilos, pourName, pourPriority, lineWidth, primitiveLock)
  const r = await eda.pcb_PrimitivePour.create(netName || 'GND', 1, polygon, 'solid', false, '探针覆铜', 5, 10, false);
  pourId = r && r.getState_PrimitiveId ? r.getState_PrimitiveId() : null;
  const ids = await eda.pcb_PrimitivePour.getAllPrimitiveId();
  out.checks.pourCreate = { pass: ok(r) && Array.isArray(ids) && ids.length > 0, pourCount: Array.isArray(ids) ? ids.length : null, netUsed: netName || 'GND', primitiveId: pourId };
} catch (e) { fail('pourCreate', e); }

// 3. rebuild 全部铜皮
try {
  const r = await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
  out.checks.pourRebuildAll = { pass: ok(r) || r === undefined, value: r };
} catch (e) { fail('pourRebuildAll', e); }

// 4. 删除覆铜
try {
  const ids = await eda.pcb_PrimitivePour.getAllPrimitiveId();
  if (Array.isArray(ids) && ids.length) {
    const r = await eda.pcb_PrimitivePour.delete(ids[ids.length - 1]);
    const after = await eda.pcb_PrimitivePour.getAllPrimitiveId();
    out.checks.pourDelete = { pass: ok(r) && Array.isArray(after) && after.length < ids.length, before: ids.length, after: Array.isArray(after) ? after.length : null };
  } else {
    out.checks.pourDelete = { pass: false, error: 'no pour to delete' };
  }
} catch (e) { fail('pourDelete', e); }

// 5. DRC 明细（含分组）
try {
  const r = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
  out.checks.drcDetailed = { pass: ok(r), state: r && r.state, totalCount: r && r.totalCount, keys: r ? Object.keys(r).slice(0, 12) : null };
} catch (e) { fail('drcDetailed', e); }

return out;
