// 闭环写回：把语义图 diff 转成 EDA 图元 API 调用。
// 用法：lceda-pro invoke --session <id> --args '{"ops":[...]}' --code-file probe/write_back.js
// ops 格式：
//   {"op":"delete","kind":"line|via|pour","id":"primitiveId"}
//   {"op":"create","kind":"line","params":{"net":"","layer":1,"x1":..,"y1":..,"x2":..,"y2":..,"width":..}}
//   {"op":"create","kind":"via","params":{"net":"","x":..,"y":..,"hole":..,"diameter":..}}
//   {"op":"modify","kind":"line","id":"...","set":{"lineWidth":16}}
// 前置：PCB 文档已激活（见 00e_activate_pcb.js）
// 签名依据：阶段1 probe/api-docs/methods/*.json 实测导出
const args = __CLI__.args || {};
const ops = args.ops || [];
const result = { ok: true, executed: [], errors: [] };

const CLASS = {
  line: 'pcb_PrimitiveLine', via: 'pcb_PrimitiveVia', pour: 'pcb_PrimitivePour'
};
const SETTER = {
  // 走线字段（阶段1实测 probe/04_pcb_rw.js 背书的 setState_* 链）
  lineWidth: 'setState_LineWidth', net: 'setState_Net', layer: 'setState_Layer',
  startX: 'setState_StartX', startY: 'setState_StartY',
  endX: 'setState_EndX', endY: 'setState_EndY',
  // 过孔字段（实测 API 文档 probe/api-docs/methods/PCB_PrimitiveVia__create.json
  // 的 typeFields 明确列出 setState_X/Y/HoleDiameter/Diameter/Net，done() 提交）
  x: 'setState_X', y: 'setState_Y',
  hole: 'setState_HoleDiameter', diameter: 'setState_Diameter'
};

for (const o of ops) {
  try {
    const cls = CLASS[o.kind];
    if (!cls || !eda[cls]) throw new Error('unknown kind: ' + o.kind);
    let detail = null;
    if (o.op === 'delete') {
      if (!o.id) throw new Error('delete requires id');
      detail = await eda[cls].delete(o.id);
    } else if (o.op === 'create') {
      const p = o.params || {};
      if (o.kind === 'line') {
        // create(net, layer, startX, startY, endX, endY, lineWidth)
        detail = await eda[cls].create(p.net || '', p.layer || 1, p.x1, p.y1, p.x2, p.y2, p.width || 10);
      } else if (o.kind === 'via') {
        // create(net, x, y, holeDiameter, diameter)
        detail = await eda[cls].create(p.net || '', p.x, p.y, p.hole, p.diameter);
      } else {
        throw new Error('pour create requires polygon; use dedicated flow');
      }
    } else if (o.op === 'modify') {
      if (!o.id) throw new Error('modify requires id');
      const obj = await eda[cls].get(o.id);
      if (!obj) throw new Error('primitive not found: ' + o.id);
      for (const [k, v] of Object.entries(o.set || {})) {
        const fn = SETTER[k];
        if (!fn || typeof obj[fn] !== 'function') throw new Error('unsupported field: ' + k);
        obj[fn](v);
      }
      detail = await obj.done();
    } else {
      throw new Error('unknown op: ' + o.op);
    }
    result.executed.push({ op: o.op, kind: o.kind, id: o.id || null, ok: true });
  } catch (e) {
    result.ok = false;
    result.errors.push({ op: o.op, kind: o.kind, id: o.id || null, error: String(e && e.stack || e) });
  }
}

// 写后回读：三类图元计数（核对落地）
result.readback = {};
for (const [k, cls] of Object.entries(CLASS)) {
  try {
    const ids = await eda[cls].getAllPrimitiveId();
    result.readback[k] = Array.isArray(ids) ? ids.length : null;
  } catch (e) {
    result.readback[k] = 'error: ' + String(e);
  }
}
return result;
