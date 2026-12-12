// Lv.2 NE555无稳态网络：标准接法 + CTRL旁路 + RESET接VCC + 双LED交替
const p=await eda.dmt_Project.getCurrentProjectInfo();
const ctx={projectId:p.uuid,schematicName:p.data[0].schematic.name,pageName:p.data[0].schematic.page[0].name};
const pin={
 U1:{GND:[65,315],TRIG:[65,305],OUT:[65,295],RESET:[65,285],CTRL:[255,285],THRESH:[255,295],DISCH:[255,305],VCC:[255,315]},
 R1:{p1:[320,160],p2:[320,200]}, R2:{p1:[320,380],p2:[320,420]},
 C1:{p1:[320,540],p2:[320,500]}, C2:{p1:[60,200],p2:[60,240]}, C3:{p1:[60,360],p2:[60,320]},
 R3:{p1:[560,180],p2:[560,220]}, R4:{p1:[560,400],p2:[560,440]},
 D1:{A:[730,200],K:[690,200]}, D2:{A:[730,420],K:[690,420]},
 J1:{p1:[40,505],p2:[40,495]},
};
const nets=[
 ['VCC',    [['J1','p1'],['U1','VCC'],['U1','RESET'],['C3','p1'],['R1','p1'],['R4','p1']]],
 ['GND',    [['J1','p2'],['U1','GND'],['C3','p2'],['C2','p2'],['C1','p2'],['D1','K']]],
 ['DISCH',  [['U1','DISCH'],['R1','p2'],['R2','p2']]],
 ['TIMING', [['U1','TRIG'],['U1','THRESH'],['R2','p1'],['C1','p1']]],
 ['CTRL',   [['U1','CTRL'],['C2','p1']]],
 ['OUT',    [['U1','OUT'],['R3','p1'],['D2','K']]],
 ['LED1_A', [['R3','p2'],['D1','A']]],
 ['LED2_A', [['R4','p2'],['D2','A']]],
];
let added=0; const errors=[];
for(const [net,pts] of nets) for(const [dev,pk] of pts){
  const [x,y]=pin[dev][pk];
  const r=await eda.sch_SourcePrimitiveAttribute.addNetLabel({...ctx,net,x,y,rotation:0,mirror:false});
  if(r&&r.ok===false) errors.push({net,dev,pk,err:r.error}); else added++;
}
return {added,errors,nets:nets.map(n=>({name:n[0],points:n[1].length})),totalNets:nets.length};
