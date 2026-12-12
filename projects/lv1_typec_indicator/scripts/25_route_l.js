// Lv.1 L形布线：每条连接走两段(垂直+水平)，避开焊盘密集行，8mil细线
for (const id of await eda.pcb_PrimitiveLine.getAllPrimitiveId()) await eda.pcb_PrimitiveLine.delete(id);
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const pins=[];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for (const p of ps) if (p.net) pins.push({des,num:p.padNumber,net:p.net,x:p.x,y:p.y});
}
const byNet={}; for(const p of pins)(byNet[p.net]||=[]).push(p);
// 所有焊盘位置(用于避让)
const allPads=pins.map(p=>({x:p.x,y:p.y}));
function segClear(x1,y1,x2,y2,skip){
  // 检查线段是否靠近其它焊盘(<45mil)
  for(const p of allPads){
    if(skip.some(s=>Math.abs(s.x-p.x)<1&&Math.abs(s.y-p.y)<1)) continue;
    // 点到线段距离
    const dx=x2-x1,dy=y2-y1,L=dx*dx+dy*dy;
    let t=L?((p.x-x1)*dx+(p.y-y1)*dy)/L:0; t=Math.max(0,Math.min(1,t));
    const d=Math.hypot(p.x-(x1+t*dx),p.y-(y1+t*dy));
    if(d<45) return false;
  }
  return true;
}
let created=0; const errors=[];
for(const [net,ps] of Object.entries(byNet)){
  if(ps.length<2) continue;
  const remaining=ps.slice(1); let cur=ps[0];
  while(remaining.length){
    let bi=0,bd=Infinity;
    for(let i=0;i<remaining.length;i++){const d=Math.hypot(remaining[i].x-cur.x,remaining[i].y-cur.y);if(d<bd){bd=d;bi=i;}}
    const nxt=remaining.splice(bi,1)[0];
    // 尝试4种L形路径 + 直连，选第一段不过近焊盘的
    const xm=(cur.x+nxt.x)/2, ym=(cur.y+nxt.y)/2;
    const paths=[
      [[cur.x,cur.y],[xm,cur.y],[xm,nxt.y],[nxt.x,nxt.y]], // H-V-H via midX
      [[cur.x,cur.y],[cur.x,ym],[nxt.x,ym],[nxt.x,nxt.y]], // V-H-V via midY
      [[cur.x,cur.y],[cur.x,nxt.y],[nxt.x,nxt.y]],          // V-H
      [[cur.x,cur.y],[nxt.x,cur.y],[nxt.x,nxt.y]],          // H-V
      [[cur.x,cur.y],[nxt.x,nxt.y]]                          // straight
    ];
    let chosen=paths[4];
    for(const pth of paths){
      let ok=true;
      for(let k=0;k+1<pth.length;k++) if(!segClear(pth[k][0],pth[k][1],pth[k+1][0],pth[k+1][1],[cur,nxt])) {ok=false;break;}
      if(ok){chosen=pth;break;}
    }
    const width=8;
    for(let k=0;k+1<chosen.length;k++){
      const r=await eda.pcb_PrimitiveLine.create(net,1,chosen[k][0],chosen[k][1],chosen[k+1][0],chosen[k+1][1],width,false).catch(e=>null);
      if(r&&r.getState_PrimitiveId)created++; else errors.push({net,k});
    }
    cur=nxt;
  }
}
return {created,errors,nets:Object.keys(byNet)};
