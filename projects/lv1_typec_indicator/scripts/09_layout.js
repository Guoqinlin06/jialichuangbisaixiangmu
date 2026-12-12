// Lv.1 PCB布局：板框 20x15mm，器件按功能分区
// 单位 mil (1mm=39.37mil)
const S = 39.37;
const W = Math.round(20*S), H = Math.round(15*S); // 787 x 591
// 删除旧板框
for (const id of await eda.pcb_PrimitivePolyline.getAllPrimitiveId()) await eda.pcb_PrimitivePolyline.delete(id);
const poly = eda.pcb_MathPolygon.createPolygon([0,0,'L',W,0,W,H,0,H,0,0]);
const outline = await eda.pcb_PrimitivePolyline.create('', 11, poly, 0.1, false);
if (!outline) throw new Error('outline failed');
// 布局(mm)：J1左上Type-C，F1电源路径，R1/R2 CC下拉靠近J1，D1/R3指示在右下
const layout = {
  J1:[4,7.5],    // Type-C 母座（左侧居中）
  R1:[10,3],     // CC1 下拉
  R2:[10,12],    // CC2 下拉
  F1:[13,7.5],   // 保险丝
  R3:[16.5,10],  // LED限流
  D1:[16.5,5],   // LED
};
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const byRef = {};
for (const c of comps) { try { byRef[c.getState_Designator()] = c.getState_PrimitiveId(); } catch(e){} }
let moved=0; const missing=[];
for (const [ref,[xmm,ymm]] of Object.entries(layout)) {
  const id = byRef[ref];
  if (!id) { missing.push(ref); continue; }
  const c = comps.find(x=>x.getState_PrimitiveId?.()===id);
  try {
    // 设置位置（尝试多种API）
    if (c?.setState_Position) c.setState_Position({x: Math.round(xmm*S), y: Math.round(ymm*S)});
    else if (c?.setState_X) { c.setState_X(Math.round(xmm*S)); c.setState_Y(Math.round(ymm*S)); }
    moved++;
  } catch(e) { missing.push(ref+':'+String(e).slice(0,40)); }
}
await new Promise(r=>setTimeout(r,500));
return { boardMm:[20,15], boardMil:[W,H], outline: !!outline, compCount: ids.length, moved, missing, byRef: Object.keys(byRef) };
