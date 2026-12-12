// Lv.2 放置11个器件
const p=await eda.dmt_Project.getCurrentProjectInfo();
const ctx={projectId:p.uuid,schematicName:p.data[0].schematic.name,pageName:p.data[0].schematic.page[0].name};
const LIB='0819f05c4eef4c71ace90d822a990e87';
// [位号,器件名,x,y,rotation]
const parts=[
 ['U1','NE555D',                160,300,0],   // 定时器
 ['R1','QR0603B47K0P05Z',       320,180,90],  // 定时R1 47k
 ['R2','QR0603B47K0P05Z',       320,400,90],  // 定时R2 47k
 ['C1','CAP-SMD 4*5 10uF ±10% 16V',320,520,0],// 定时C 10uF
 ['C2','CSA0603X7R103K251JT',   60,220,90],   // CTRL 10nF
 ['C3','100nF/0603/50V',        60,340,90],   // 电源去耦100nF
 ['R3','CR0603F220RP05Z',       560,200,90],  // LED1限流
 ['R4','CR0603F220RP05Z',       560,420,90],  // LED2限流
 ['D1','红色LED',               700,200,0],   // LED1 OUT->GND
 ['D2','红色LED',               700,420,0],   // LED2 VCC->OUT
 ['J1','2P2.54单排针',          60,500,0],    // 5V排针
];
const placed=[];
for(const [ref,name,x,y,rotation] of parts){
  const r=await eda.sch_SourcePrimitiveComponent.add({...ctx,libraryUuid:LIB,name,x,y,designator:ref,rotation,mirror:false});
  placed.push({ref,name,ok:!!r?.ok,id:r?.value?.primitiveId||null,err:r?.error||null});
}
return {placed};
