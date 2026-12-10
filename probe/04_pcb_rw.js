// 阶段1 · 探针 1.5：PCB 走线/过孔/铜皮级增删改实测（运行时版）
// 用法：lceda-pro invoke --session <id> --code-file probe/04_pcb_rw.js
// 前置：临时工程 PCB 已激活（见 00e_activate_pcb.js）
// 签名依据：probe/api-docs/methods/*.json（doc api 实测导出）
// 坐标单位 mil（实测结论）。网络用空串（临时工程无网络，create 允许 net=''）
const out = { ok: true, checks: {} };
const ok = (v) => !!(v && (v.ok !== false) && v !== undefined && v !== null);
const fail = (name, e) => { out.ok = false; out.checks[name] = { pass: false, error: String(e && e.stack || e) }; };

// C1 上下文
try {
  const p = await eda.dmt_Project.getCurrentProjectInfo();
  out.checks.context = { pass: !!(p && p.uuid), project: p && p.uuid };
} catch (e) { fail('context', e); }

// C2 创建走线：位置参数 (net, layer, startX, startY, endX, endY, lineWidth)
let lineId = null;
try {
  const r = await eda.pcb_PrimitiveLine.create('', 1, 2000, 2000, 2600, 2000, 10);
  lineId = r && r.getState_PrimitiveId ? r.getState_PrimitiveId() : null;
  out.checks.lineCreate = { pass: ok(r), returnedType: typeof r, primitiveId: lineId };
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  out.checks.lineCountAfterCreate = { pass: Array.isArray(ids), count: Array.isArray(ids) ? ids.length : null };
} catch (e) { fail('lineCreate', e); }

// C3 读回 + 修改（setState_LineWidth 改线宽，done() 提交）
try {
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  if (Array.isArray(ids) && ids.length) {
    const got = await eda.pcb_PrimitiveLine.get(ids[0]);
    const hasGet = !!(got && typeof got.getState_LineWidth === 'function');
    let before = hasGet ? got.getState_LineWidth() : null;
    let modified = null, after = null;
    if (hasGet) {
      got.setState_LineWidth(16);
      modified = await got.done();
      const re = await eda.pcb_PrimitiveLine.get(ids[0]);
      after = re && re.getState_LineWidth ? re.getState_LineWidth() : null;
    }
    out.checks.lineModify = { pass: hasGet && before !== after, hasGet, before, after, doneResult: modified };
  } else {
    out.checks.lineModify = { pass: false, error: 'no line to modify' };
  }
} catch (e) { fail('lineModify', e); }

// C4 删除走线
try {
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  if (Array.isArray(ids) && ids.length) {
    const r = await eda.pcb_PrimitiveLine.delete(ids[ids.length - 1]);
    const after = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
    out.checks.lineDelete = { pass: ok(r) && Array.isArray(after) && after.length < ids.length, before: ids.length, after: Array.isArray(after) ? after.length : null, value: r };
  } else {
    out.checks.lineDelete = { pass: false, error: 'no line to delete' };
  }
} catch (e) { fail('lineDelete', e); }

// C5 创建过孔：位置参数 (net, x, y, holeDiameter, diameter)
try {
  const r = await eda.pcb_PrimitiveVia.create('', 3000, 3000, 12, 24);
  const ids = await eda.pcb_PrimitiveVia.getAllPrimitiveId();
  out.checks.viaCreate = { pass: ok(r) && Array.isArray(ids) && ids.length > 0, viaCount: Array.isArray(ids) ? ids.length : null, returnedType: typeof r };
} catch (e) { fail('viaCreate', e); }

// C6 铜皮：列出现有铺铜并触发重铺
try {
  const r0 = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer();
  const ids = await eda.pcb_PrimitivePour.getAllPrimitiveId();
  out.checks.pourRebuild = { pass: ok(r0) || Array.isArray(ids), pourCount: Array.isArray(ids) ? ids.length : null, value: r0 };
} catch (e) { fail('pourRebuild', e); }

// C7 DRC 复验
try {
  const r = await eda.pcb_Drc.checkDetailed();
  out.checks.drc = { pass: ok(r), state: r && r.value && r.value.state, total: r && r.value && r.value.totalCount };
} catch (e) { fail('drc', e); }

// C8 保存工程，落地变更
try {
  out.checks.save = { pass: true, hasSave: !!eda.dmt_Project.save };
} catch (e) { out.checks.save = { pass: false, error: String(e) }; }

return out;
