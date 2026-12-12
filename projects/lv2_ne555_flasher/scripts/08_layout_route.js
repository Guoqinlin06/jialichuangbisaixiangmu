// Lv.2 布局(30x20mm) + L形布线（复用Lv1验证过的策略）
const S=39.37, W=Math.round(30*S), H=Math.round(20*S); // 1181x787mil
for(const id of await eda.pcb_PrimitivePolyline.getAllPrimitiveId()) await eda.pcb_PrimitivePolyline.delete(id);
const poly=eda.pcb_MathPolygon.createPolygon([0,0,'L',W,0,W,H,0,H,0,0]);
await eda.pcb_PrimitivePolyline.create('',11,poly,0.1,false);
// 布局(mm)：U1中间，定时RC靠左，LED在右，排针左下
const layout={U1:[15,10],R1:[8,6],R2:[8,12],C1:[8,17],C2:[4,7],C3:[4,13],
  R3:[21,6],R4:[21,14],D1:[26,6],D2:[26,14],J1:[3,10]};
const ids=await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps=await eda.pcb_PrimitiveComponent.get(ids);
const byRef={}; for(const c of comps){try{byRef[c.getState_Designator()]=c.getState_PrimitiveId();}catch(e){}}
let moved=0; const missing=[];
for(const [ref,[xmm,ymm]] of Object.entries(layout)){
  const id=byRef[ref]; if(!id){missing.push(ref);continue;}
  const c=comps.find(x=>x.getState_PrimitiveId?.()===id);
  try{ if(c?.setState_Position) c.setState_Position({x:Math.round(xmm*S),y:Math.round(ymm*S)});
       else if(c?.setState_X){c.setState_X(Math.round(xmm*S));c.setState_Y(Math.round(ymm*S));} moved++; }
  catch(e){missing.push(ref+':'+String(e).slice(0,30));}
}
await new Promise(r=>setTimeout(r,500));
// 读焊盘
const pins=[];
for(const c of comps){
  const des=c.getState_Designator?.()||'?';
  const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for(const pp of ps) if(pp.net) pins.push({des,num:pp.padNumber,net:pp.net,x:pp.x,y:pp.y});
}
const allPads=pins.map(p=>({x:p.x,y:p.y}));
function segClear(x1,y1,x2,y2,skip){
  for(const p of allPads){ if(skip.some(s=>Math.abs(s.x-p.x)<1&&Math.abs(s.y-p.y)<1))continue;
    const dx=x2-x1,dy=y2-y1,L=dx*dx+dy*dy; let t=L?((p.x-x1)*dx+(p.y-y1)*dy)/L:0; t=Math.max(0,Math.min(1,t));
    if(Math.hypot(p.x-(x1+t*dx),p.y-(y1+t*dy))<42)return false; }
  return true;
}
const byNet={}; for(const p of pins)(byNet[p.net]||=[]).push(p);
let created=0; const errors=[];
for(const [net,ps] of Object.entries(byNet)){
  if(ps.length<2)continue;
  const remaining=ps.slice(1); let cur=ps[0];
  while(remaining.length){
    let bi=0,bd=Infinity;
    for(let i=0;i<remaining.length;i++){const d=Math.hypot(remaining[i].x-cur.x,remaining[i].y-cur.y);if(d<bd){bd=d;bi=i;}}
    const nxt=remaining.splice(bi,1)[0];
    const xm=(cur.x+nxt.x)/2,ym=(cur.y+nxt.y)/2;
    const paths=[[[cur.x,cur.y],[xm,cur.y],[xm,nxt.y],[nxt.x,nxt.y]],
                 [[cur.x,cur.y],[cur.x,ym],[nxt.x,ym],[nxt.x,nxt.y]],
                 [[cur.x,cur.y],[cur.x,nxt.y],[nxt.x,nxt.y]],
                 [[cur.x,cur.y],[nxt.x,cur.y],[nxt.x,nxt.y]],
                 [[cur.x,cur.y],[nxt.x,nxt.y]]];
    let chosen=paths[4];
    for(const pth of paths){let ok=true;for(let k=0;k+1<pth.length;k++)if(!segClear(pth[k][0],pth[k][1],pth[k+1][0],pth[k+1][1],[cur,nxt])){ok=false;break;}if(ok){chosen=pth;break;}}
    for(let k=0;k+1<chosen.length;k++){
      const r=await eda.pcb_PrimitiveLine.create(net,1,chosen[k][0],chosen[k][1],chosen[k+1][0],chosen[k+1][1],8,false).catch(()=>null);
      if(r&&r.getState_PrimitiveId)created++;else errors.push({net,k});
    }
    cur=nxt;
  }
}
return {board:[30,20],moved,missing,compCount:ids.length,pinCount:pins.length,created,errors,nets:Object.keys(byNet)};
