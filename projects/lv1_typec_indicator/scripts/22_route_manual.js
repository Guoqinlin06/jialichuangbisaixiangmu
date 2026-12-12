// Lv.1 手动布线：同网络焊盘链式直连（电源20mil/信号10mil）
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const pins = [];
for (const c of comps) {
  const des=c.getState_Designator?.()||'?';
  const ps=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
  for (const p of ps) if (p.net) pins.push({des, num:p.padNumber, net:p.net, x:p.x, y:p.y, layer:p.layer});
}
// 按网络分组
const byNet={};
for (const p of pins) { (byNet[p.net] ||= []).push(p); }
const widthOf = n => ['GND','5V','VBUS_IN'].includes(n)?20:10;
let created=0; const errors=[]; const detail={};
for (const [net, ps] of Object.entries(byNet)) {
  if (ps.length<2) { detail[net]='single'; continue; }
  // 最近邻链式：从第一个点出发，每次连最近未连点
  const remaining=ps.slice(1); let cur=ps[0]; const links=[];
  while(remaining.length){
    let bi=0, bd=Infinity;
    for (let i=0;i<remaining.length;i++){
      const d=Math.hypot(remaining[i].x-cur.x, remaining[i].y-cur.y);
      if (d<bd){bd=d;bi=i;}
    }
    const nxt=remaining.splice(bi,1)[0];
    // 直线连接；电源在底层2，信号在顶层1
    const layer = ['GND','5V','VBUS_IN'].includes(net)?2:1;
    const r = await eda.pcb_PrimitiveLine.create(net, layer, cur.x, cur.y, nxt.x, nxt.y, widthOf(net), false).catch(e=>({err:String(e)}));
    if (r && r.getState_PrimitiveId) created++; else errors.push({net, from:cur.des+'.'+cur.num, to:nxt.des+'.'+nxt.num, err:JSON.stringify(r).slice(0,80)});
    links.push(cur.des+'.'+cur.num+'->'+nxt.des+'.'+nxt.num); cur=nxt;
  }
  detail[net]=links;
}
return { pinCount:pins.length, nets:Object.keys(byNet), created, errors, detail };
