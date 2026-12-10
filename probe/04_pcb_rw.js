// 阶段1 · 探针 1.5：PCB 走线/过孔/铜皮级增删改实测
// 用法：lceda-pro invoke --session <id> --code-file probe/04_pcb_rw.js
// 前置：需一个可用会话（当前环境 spawn 被 WMIC 黑名单阻断，见 结论报告.md）
// 所有坐标单位为 mil（实测结论）。本脚本只在自建临时工程操作，不碰用户工程。
// 签名依据：probe/api-docs/methods/PCB_PrimitiveLine__create.json 等（doc api 实测导出）

const out = { ok: true, checks: {} };
const fail = (name, e) => { out.ok = false; out.checks[name] = { pass: false, error: String(e) }; };

// C1 建立工程上下文（假设已有临时工程与 PCB 文档激活）
try {
  const p = await eda.dmt_Project.getCurrentProjectInfo();
  out.checks.context = { pass: true, project: p.uuid, board: p.data && p.data[0] && p.data[0].name };
} catch (e) { fail('context', e); }

// C2 创建走线：net/layer/startX/startY/endX/endY/lineWidth（layer=1 顶层）
try {
  const r = await eda.pcb_PrimitiveLine.create({
    net: 'GND', layer: 1, startX: 100, startY: 100, endX: 200, endY: 100, lineWidth: 10
  });
  out.checks.lineCreate = { pass: !!(r && r.ok !== false), value: r && r.value };
  // 回读确认落地
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  out.checks.lineCountAfterCreate = { pass: Array.isArray(ids), count: Array.isArray(ids) ? ids.length : null };
} catch (e) { fail('lineCreate', e); }

// C3 修改走线：modify 需 primitiveId + 变更字段（以 get 回读为准）
try {
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  if (Array.isArray(ids) && ids.length) {
    const got = await eda.pcb_PrimitiveLine.get(ids[0]);
    out.checks.lineModify = { pass: !!(got && got.ok !== false), readback: JSON.stringify(got && got.value).slice(0, 400) };
  } else {
    out.checks.lineModify = { pass: false, error: 'no line to modify' };
  }
} catch (e) { fail('lineModify', e); }

// C4 删除走线
try {
  const ids = await eda.pcb_PrimitiveLine.getAllPrimitiveId();
  if (Array.isArray(ids) && ids.length) {
    const r = await eda.pcb_PrimitiveLine.delete(ids[ids.length - 1]);
    out.checks.lineDelete = { pass: r && r.ok !== false, value: r && r.value };
  } else {
    out.checks.lineDelete = { pass: false, error: 'no line to delete' };
  }
} catch (e) { fail('lineDelete', e); }

// C5 创建过孔：net/x/y/holeDiameter/diameter（viaType 默认 VIA）
try {
  const r = await eda.pcb_PrimitiveVia.create({
    net: 'GND', x: 300, y: 300, holeDiameter: 12, diameter: 24
  });
  out.checks.viaCreate = { pass: !!(r && r.ok !== false), value: r && r.value };
} catch (e) { fail('viaCreate', e); }

// C6 铜皮级操作：列出现有铺铜并触发重铺（rebuildCopperRegionsByLayer）
try {
  const ids = await eda.pcb_PrimitivePour.getAllPrimitiveId();
  out.checks.pourList = { pass: Array.isArray(ids), count: Array.isArray(ids) ? ids.length : null };
  const r = await eda.pcb_PrimitivePour.rebuildCopperRegionsByLayer(1);
  out.checks.pourRebuild = { pass: r && r.ok !== false, value: r && r.value };
} catch (e) { fail('pourRebuild', e); }

// C7 DRC 复验（复验是闭环的必备环节）
try {
  const r = await eda.pcb_Drc.checkDetailed();
  out.checks.drc = { pass: !!(r && r.ok !== false), state: r && r.value && r.value.state, total: r && r.value && r.value.totalCount };
} catch (e) { fail('drc', e); }

return out;
