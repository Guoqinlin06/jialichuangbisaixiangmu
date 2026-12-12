// Lv.4 布线：D+/D- 差分对（含 Type-C 出口换层 + 蛇形等长）、电源、信号、GND 过孔、底层铺铜
// 差分对策略（依据 WCH CH340 手册「D+ 与 D- 贴近平行、两侧铺地」与 USB 2.0 全速规则）：
//   1) Type-C 的 DP/DN 焊盘在母座上交错排列（A6=DP、A7=DN、B6=DP、B7=DN），
//      在单层上无法完成 A6-B6 / A7-B7 短接，因此 DN 在焊盘外侧走底层换层一次；
//   2) DP 全程顶层，在 D1 与 U1 之间做 3 段蛇形，补偿 DN 因换层多出的长度；
//   3) 两条线自 Type-C 焊盘到 CH340C 引脚全程并行，两端各留 10mil 等距。
const S = 39.3701;
const TOP = 1, BOTTOM = 2, OUTLINE = 11;
const PW = 30;  // 电源线宽 mil（VBUS，载流 ≥1A @1oz）
const MW = 15;  // 次级电源/控制
const SW = 10;  // 信号线宽 mil（USB 全速、串口）
const VIA_HOLE = 12, VIA_D = 24;

{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}

// 清理旧走线/过孔/铺铜
for (const id of (await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveLine.delete(id);
for (const id of (await eda.pcb_PrimitiveVia.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitiveVia.delete(id);
for (const id of (await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => [])) || []) await eda.pcb_PrimitivePour.delete(id);
await new Promise((r) => setTimeout(r, 600));

// 折线 → 多段直线
async function poly(net, layer, width, pts) {
  let n = 0;
  for (let i = 0; i + 1 < pts.length; i++) {
    const [x1, y1] = pts[i], [x2, y2] = pts[i + 1];
    if (x1 === x2 && y1 === y2) continue;
    const r = await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false);
    if (r) n++;
  }
  return n;
}
async function via(net, x, y) {
  return !!(await eda.pcb_PrimitiveVia.create(net, x, y, VIA_HOLE, VIA_D));
}

const routes = [];
let segs = 0;

// ============ 1. USB_DP（顶层，含蛇形等长） ============
const dp = [
  // A6 (312.6,383.8) 向右出线 → 下到 336.6 → 进 ESD 左侧 pin6
  [312.6, 383.8], [400, 383.8], [400, 336.6], [485.8, 336.6],
];
segs += await poly('USB_DP', TOP, SW, dp);
// B6 (312.6,344.5) → 右 → 上到 336.6 汇入
segs += await poly('USB_DP', TOP, SW, [[312.6, 344.5], [355, 344.5], [355, 336.6], [400, 336.6]]);
// ESD 内部 flow-through：pin6 → pin1
segs += await poly('USB_DP', TOP, SW, [[485.8, 336.6], [576.2, 336.6]]);
// pin1 → 下到 310 → 蛇形（3 段，抬高 45mil）→ 805 → U1.pin5 下缘
const dpSerp = [
  [576.2, 336.6], [576.2, 310], [600, 310],
  [600, 355], [630, 355], [630, 310],
  [660, 310], [660, 355], [690, 355], [690, 310],
  [720, 310], [720, 355], [750, 355], [750, 310],
  [805, 310], [805, 301.2],
];
segs += await poly('USB_DP', TOP, SW, dpSerp);

// ============ 2. USB_DN（Type-C 出口换层，其余顶层） ============
// A7 → 焊盘外侧打孔下底层
segs += await poly('USB_DN', TOP, SW, [[312.6, 364.2], [340, 364.2]]);
await via('USB_DN', 340, 364.2);
// B7 → 焊盘外侧打孔下底层
segs += await poly('USB_DN', TOP, SW, [[312.6, 403.5], [355, 403.5]]);
await via('USB_DN', 355, 403.5);
// 底层短接 + 走到 ESD 左下方
segs += await poly('USB_DN', BOTTOM, SW, [[340, 364.2], [340, 403.5], [355, 403.5]]);
segs += await poly('USB_DN', BOTTOM, SW, [[355, 403.5], [430, 403.5], [430, 411.4]]);
await via('USB_DN', 430, 411.4);
// 顶层回到 ESD pin4，穿过本体到 pin3
segs += await poly('USB_DN', TOP, SW, [[430, 411.4], [485.8, 411.4]]);
segs += await poly('USB_DN', TOP, SW, [[485.8, 411.4], [576.2, 411.4]]);
// pin3 → 上到 440 → 右到 855 → 下到 U1.pin6 下缘
segs += await poly('USB_DN', TOP, SW, [[576.2, 411.4], [576.2, 440], [855, 440], [855, 301.2]]);

// ============ 3. VBUS_5V ============
// 顶层：两个 VBUS 脚汇到 D1.pin5（左侧），再出过孔下底层
segs += await poly('VBUS_5V', TOP, PW, [[312.6, 468.5], [460, 468.5], [460, 374], [485.8, 374]]);
segs += await poly('VBUS_5V', TOP, PW, [[312.6, 279.5], [460, 279.5], [460, 374]]);
await via('VBUS_5V', 450, 374);
segs += await poly('VBUS_5V', TOP, PW, [[460, 374], [450, 374]]);
// 底层主干 → C1 / U2.VIN / U2.CE / JP1.1 / J2.6
segs += await poly('VBUS_5V', BOTTOM, PW, [[450, 374], [450, 615], [472.6, 615]]);
await via('VBUS_5V', 472.6, 615);
segs += await poly('VBUS_5V', BOTTOM, PW, [[450, 555], [651.6, 555]]);
await via('VBUS_5V', 651.6, 555);
segs += await poly('VBUS_5V', BOTTOM, PW, [[651.6, 555], [760, 555], [760, 596.6]]);
await via('VBUS_5V', 760, 596.6);
segs += await poly('VBUS_5V', TOP, SW, [[736, 596.6], [760, 596.6]]);
segs += await poly('VBUS_5V', BOTTOM, PW, [[760, 555], [1022, 555], [1022, 642]]);
segs += await poly('VBUS_5V', BOTTOM, PW, [[1022, 642], [1022, 100], [1311, 100], [1311, 124]]);

// ============ 4. VCC_CH340 ============
// U1.pin16 → 上 530 → 左 420 → C4.pin1
segs += await poly('VCC_CH340', TOP, MW, [[605, 493.1], [605, 530], [420, 530], [394, 530]]);
segs += await poly('VCC_CH340', TOP, MW, [[394, 530], [394, 543.4]]);
// U1.pin16 → 右到 1000 → 下到 118 → D2.pin1；分支到 D3.pin2
segs += await poly('VCC_CH340', TOP, MW, [[605, 530], [1000, 530], [1000, 118], [911.5, 118]]);
segs += await poly('VCC_CH340', TOP, MW, [[911.5, 209], [911.5, 190], [1000, 190]]);
// JP1.2 → JP2.2
segs += await poly('VCC_CH340', TOP, MW, [[1122, 642], [1120, 642], [1120, 545], [1138, 545]]);
// JP2.2 → J2.2
segs += await poly('VCC_CH340', TOP, MW, [[1172, 545], [1236, 545], [1236, 524], [1278, 524]]);
// 底层桥：JP1.2 与 JP2.2 之间另加一条底层保证跳线两档都通
segs += await poly('VCC_CH340', BOTTOM, MW, [[1122, 642], [1122, 545]]);

// ============ 5. V3 ============
segs += await poly('V3', TOP, SW, [[755, 301.2], [755, 320], [565, 320], [565, 135]]);
segs += await poly('V3', TOP, SW, [[755, 301.2], [755, 340], [1040, 340], [1040, 511]]);

// ============ 6. 3V3 ============
segs += await poly('3V3', TOP, MW, [[651.6, 687.4], [750, 687.4], [750, 602.6], [791, 602.6]]);
segs += await poly('3V3', TOP, MW, [[807, 602.6], [850, 602.6], [850, 700], [1222, 700], [1222, 676]]);
segs += await poly('3V3', TOP, MW, [[1188, 642], [1180, 642], [1180, 500], [1212, 500], [1212, 224], [1278, 224]]);

// ============ 7. TXD / RXD ============
segs += await poly('TXD', TOP, SW, [[655, 232.5], [655, 150], [730.3, 150], [730.3, 135]]);
segs += await poly('TXD', TOP, SW, [[730.3, 101], [730.3, 85], [1268, 85], [1268, 424], [1278, 424]]);
segs += await poly('RXD', TOP, SW, [[705, 232.5], [705, 226], [730.3, 226]]);
segs += await poly('RXD', TOP, SW, [[730.3, 192], [730.3, 180], [1252, 180], [1252, 324], [1278, 324]]);

// ============ 8. LED_TX / LED_RX ============
segs += await poly('LED_TX', TOP, SW, [[789.7, 118], [852.5, 118]]);
segs += await poly('LED_RX', TOP, SW, [[789.7, 209], [852.5, 209]]);

// ============ 9. CC1 / CC2 ============
segs += await poly('CC1', TOP, SW, [[312.6, 423.2], [330, 423.2], [330, 500], [560, 500], [560, 200], [250, 200], [250, 118]]);
segs += await poly('CC2', TOP, SW, [[312.6, 305.1], [330, 305.1], [330, 140], [399.3, 140], [399.3, 135]]);

// ============ 10. GND 过孔（底层整板铺铜提供连通） ============
const gndVias = [
  [551.4, 605], [807, 715], [606.6, 85], [394, 630],
  [605, 205], [655, 440], [689, 630], [309.7, 85], [458.7, 85], [620, 374],
];
let viaN = 0;
for (const [x, y] of gndVias) { if (await via('GND', x, y)) viaN++; }
// D1.pin2 GND → 出线到过孔
segs += await poly('GND', TOP, MW, [[576.2, 374], [620, 374]]);
// 其余 SMD 地脚到过孔的短线
segs += await poly('GND', TOP, MW, [[551.4, 571], [551.4, 605]]);
segs += await poly('GND', TOP, MW, [[807, 681.4], [807, 715]]);
segs += await poly('GND', TOP, MW, [[606.6, 118], [606.6, 85]]);
segs += await poly('GND', TOP, MW, [[394, 598.6], [394, 630]]);
segs += await poly('GND', TOP, MW, [[605, 266.9], [605, 205]]);
segs += await poly('GND', TOP, MW, [[655, 493.1], [655, 440]]);
segs += await poly('GND', TOP, MW, [[689, 596.6], [689, 630]]);
segs += await poly('GND', TOP, MW, [[309.7, 118], [309.7, 85]]);
segs += await poly('GND', TOP, MW, [[458.7, 118], [458.7, 85]]);

// ============ 11. 底层整板 GND 铺铜 ============
const W = 1378, H = 709;
const pourPoly = eda.pcb_MathPolygon.createPolygon([20, 20, 'L', W + 20, 20, W + 20, H + 20, 20, H + 20, 20, 20]);
const pourOk = await eda.pcb_PrimitivePour.create('GND', BOTTOM, pourPoly, 'solid', true, 'GND_BOTTOM', 1, 8, false);

await eda.pcb_Document.save();
await new Promise((r) => setTimeout(r, 1500));

const passed = await eda.pcb_Drc.check(true, false, false);
let detail = null;
if (!passed) detail = await eda.pcb_Drc.checkDetailed().catch((e) => ({ error: String(e) }));
const vios = (detail?.violations || []).map((v) => ({ rule: v.ruleName, type: v.errorType, o1: v.obj1Type, o2: v.obj2Type, min: v.minDistance, clr: v.clearance }));
const byType = {};
for (const v of vios) byType[v.type + '/' + v.o1 + '-' + v.o2] = (byType[v.type + '/' + v.o1 + '-' + v.o2] || 0) + 1;
return { segs, viaN, pourOk, passed, violationCount: vios.length, byType, vios: vios.slice(0, 30) };
