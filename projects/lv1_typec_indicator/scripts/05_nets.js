// Lv.1 网络标签：CC1/CC2 各自独立接5.1k下拉到GND（绝不省/合并）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const pin = {
  J1: { VBUS1:[90,200], VBUS2:[90,250], GND1:[90,260], GND2:[90,310], CC1:[90,300], CC2:[90,240] },
  R1: { p1:[280,140], p2:[280,180] },   // CC1下拉5.1k
  R2: { p1:[280,300], p2:[280,340] },   // CC2下拉5.1k
  F1: { p1:[400,240], p2:[440,240] },
  D1: { K:[610,200], A:[650,200] },
  R3: { p1:[620,300], p2:[620,340] },
};
// [网络名, [[器件,引脚],...]]
const nets = [
  ['GND',      [['J1','GND1'],['J1','GND2'],['R1','p2'],['R2','p2'],['D1','K']]],
  ['VBUS_IN',  [['J1','VBUS1'],['J1','VBUS2'],['F1','p1']]],
  ['5V',       [['F1','p2'],['R3','p1']]],
  ['CC1',      [['J1','CC1'],['R1','p1']]],   // 独立CC1
  ['CC2',      [['J1','CC2'],['R2','p1']]],   // 独立CC2
  ['LED_A',    [['D1','A'],['R3','p2']]],
];
let added=0; const errors=[];
for (const [net, pts] of nets) {
  for (const [dev, pk] of pts) {
    const [x,y] = pin[dev][pk];
    const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net, x, y, rotation: 0, mirror: false });
    if (r && r.ok === false) errors.push({net,dev,pk,err:r.error}); else added++;
  }
}
return { added, errors, nets: nets.map(n=>({name:n[0],points:n[1].length})), totalNets: nets.length };
