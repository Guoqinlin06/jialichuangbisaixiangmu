// Lv.3 AMS1117 电源模块网络
// 极性实测（sch_raw.svg）：D1 SS34 三角形顶点指向 x=225 阴极横线 → pin1(210)=K 阴极, pin2(250)=A 阳极
//                        D2 LED pin1=K, pin2=A
//                        U1 AMS1117-3.3 SOT-223: 1=GND, 2=VOUT, 3=VIN, 4=VOUT(散热片)
// 电流方向：J1.1(5V) → D1.A → D1.K → VIN → U1 → 3V3 → J2.1 / R1 → LED → GND
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const pin = {
  J1: { 1: [60, 305], 2: [60, 295] },
  D1: { A: [250, 300], K: [210, 300] }, // A=pin2, K=pin1
  C1: { 1: [360, 420], 2: [400, 420] },
  U1: { GND: [475, 310], VOUT: [475, 300], VIN: [475, 290], TAB: [565, 300] },
  C2: { 1: [660, 420], 2: [700, 420] },
  J2: { 1: [840, 305], 2: [840, 295] },
  R1: { 1: [760, 140], 2: [760, 180] },
  D2: { A: [930, 160], K: [890, 160] }, // A=pin2, K=pin1
};
const nets = [
  // 5V 输入：排针 → 防反接二极管阳极
  ['VIN_5V', [['J1', '1'], ['D1', 'A']]],
  // 二极管阴极 → LDO 输入 + 输入电容
  ['VIN', [['D1', 'K'], ['C1', '1'], ['U1', 'VIN']]],
  // 3.3V 输出：LDO 输出脚 + 散热片 + 输出电容 + 输出排针 + 指示灯限流
  ['3V3', [['U1', 'VOUT'], ['U1', 'TAB'], ['C2', '1'], ['J2', '1'], ['R1', '1']]],
  // LED 阳极节点
  ['LED_A', [['R1', '2'], ['D2', 'A']]],
  // 地
  ['GND', [['J1', '2'], ['C1', '2'], ['U1', 'GND'], ['C2', '2'], ['J2', '2'], ['D2', 'K']]],
];
let added = 0;
const errors = [];
for (const [net, pts] of nets) {
  for (const [dev, pk] of pts) {
    const [x, y] = pin[dev][pk];
    const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net, x, y, rotation: 0, mirror: false });
    if (r && r.ok === false) errors.push({ net, dev, pk, err: r.error });
    else added++;
  }
}
return { added, errors, nets: nets.map((n) => ({ name: n[0], points: n[1].length })), totalNets: nets.length };
