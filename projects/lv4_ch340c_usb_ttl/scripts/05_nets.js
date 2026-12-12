// Lv.4 网络标签 + No-Connect 标记
// 设计要点（依据 WCH CH340 官方手册）：
//  - U1.V3 (pin4)：5V 供电时接 100nF 到 GND；3.3V 供电时接 VCC —— 由 JP2 跳线联动切换
//  - U1.R232 (pin15)：高电平启用 RS232 辅助功能（RXD 输入自动反相），TTL 模式必须接 GND
//  - U1.pin7 NC 必须悬空；pin8 OUT# 未使用悬空；pin9-14 MODEM 信号未引出
//  - D1 USBLC6-2SC6 为 flow-through 结构：pin1/pin6 同为 I/O1，pin3/pin4 同为 I/O2
//  - J1 Type-C 正反插：DP1(A6)/DP2(B6) 短接，DN1(A7)/DN2(B7) 短接
const p = await eda.dmt_Project.getCurrentProjectInfo();
const ctx = { projectId: p.uuid, schematicName: p.data[0].schematic.name, pageName: p.data[0].schematic.page[0].name };
const ids = await eda.sch_PrimitiveComponent.getAllPrimitiveId(ESCH_PrimitiveComponentType.COMPONENT, true);

// 建立 ref -> { pinNumber: {x,y,side,pinId} } 索引
const idx = {};
for (const id of ids) {
  const c = await eda.sch_SourcePrimitiveComponent.get({ ...ctx, primitiveId: id });
  const ref = c?.value?.designator;
  const g = await eda.sch_SourcePin.getGeometry({ ...ctx, primitiveId: id });
  idx[ref] = { id, pins: {} };
  for (const x of (g?.value || [])) {
    idx[ref].pins[String(x.pinNumber)] = { x: x.x, y: x.y, side: x.side, pinId: x.pinId };
  }
}

const nets = [
  // USB 5V 输入：Type-C 两个 VBUS 脚 + ESD 器件 VBUS + 输入电容 + LDO 输入/使能 + 电源跳线 + 对外 5V
  ['VBUS_5V', [['J1', 'A4B9'], ['J1', 'B4A9'], ['D1', '5'], ['C1', '1'], ['U2', '1'], ['U2', '3'], ['JP1', '1'], ['J2', '6']]],
  // USB D+ ：Type-C 正反插两脚短接 → ESD 通道1(pin1 进 / pin6 出) → CH340C UD+
  ['USB_DP', [['J1', 'A6'], ['J1', 'B6'], ['D1', '1'], ['D1', '6'], ['U1', '5']]],
  // USB D- ：同上，走 ESD 通道2(pin3/pin4)
  ['USB_DN', [['J1', 'A7'], ['J1', 'B7'], ['D1', '3'], ['D1', '4'], ['U1', '6']]],
  // Type-C CC 下拉（各 5.1k 独立，C-to-C 线缆才能取电）
  ['CC1', [['J1', 'A5'], ['R1', '1']]],
  ['CC2', [['J1', 'B5'], ['R2', '1']]],
  // CH340C 供电：由 JP1 在 5V / 3.3V 之间选择，同时供给对外 VCC 脚与两颗 LED 阳极
  ['VCC_CH340', [['JP1', '2'], ['U1', '16'], ['C4', '1'], ['JP2', '2'], ['J2', '2'], ['D2', 'A'], ['D3', 'A']]],
  // V3 联动：JP2 闭合时接 VCC（3.3V 模式），断开时只挂 100nF（5V 模式）
  ['V3', [['U1', '4'], ['C3', '1'], ['JP2', '1']]],
  // LDO 输出
  ['3V3', [['U2', '5'], ['C2', '1'], ['JP1', '3'], ['J2', '5']]],
  // 串口：TXD 为本板输出，RXD 为本板输入
  ['TXD', [['U1', '2'], ['R3', '1'], ['J2', '3']]],
  ['RXD', [['U1', '3'], ['R4', '1'], ['J2', '4']]],
  // 指示灯中间节点（阳极接 VCC，阴极经限流电阻回 TXD/RXD；信号拉低时点亮）
  ['LED_TX', [['R3', '2'], ['D2', 'K']]],
  ['LED_RX', [['R4', '2'], ['D3', 'C']]],
  // 地：Type-C 地脚 + 4 个外壳固定脚 + 全部去耦地 + CH340 R232 拉低（TTL 模式）
  ['GND', [['J1', 'A1B12'], ['J1', 'B1A12'], ['J1', '20'], ['J1', '19'], ['J1', '18'], ['J1', '17'],
           ['D1', '2'], ['C1', '2'], ['C3', '2'], ['C4', '2'], ['C2', '2'],
           ['U1', '1'], ['U1', '15'], ['U2', '2'], ['R1', '2'], ['R2', '2'], ['J2', '1']]],
];

let added = 0;
const errors = [];
for (const [net, pts] of nets) {
  for (const [dev, pk] of pts) {
    const q = idx[dev] && idx[dev].pins[String(pk)];
    if (!q) { errors.push({ net, dev, pk, err: 'pin not found' }); continue; }
    const rot = q.side === 'left' ? 180 : 0;
    const r = await eda.sch_SourcePrimitiveAttribute.addNetLabel({ ...ctx, net, x: q.x, y: q.y, rotation: rot, mirror: false });
    if (r && r.ok === false) errors.push({ net, dev, pk, err: r.error });
    else added++;
  }
}

// No-Connect：明确标记「有意不接」的引脚，避免 ERC 报浮动引脚
const ncList = [
  ['U1', '7'], ['U1', '8'], ['U1', '9'], ['U1', '10'], ['U1', '11'], ['U1', '12'], ['U1', '13'], ['U1', '14'],
  ['U2', '4'],
  ['J1', 'B8'], ['J1', 'A8'],
];
const nc = [];
for (const [dev, pk] of ncList) {
  const q = idx[dev] && idx[dev].pins[String(pk)];
  if (!q) { nc.push({ dev, pk, ok: false, err: 'pin not found' }); continue; }
  const r = await eda.sch_SourcePin.setNoConnect({ ...ctx, primitiveId: idx[dev].id, pinId: q.pinId, noConnect: true });
  nc.push({ dev, pk, ok: r?.ok !== false, err: r?.error || null });
}

return {
  labelCount: added,
  netCount: nets.length,
  errors,
  ncSet: nc.filter((x) => x.ok).length,
  ncFail: nc.filter((x) => !x.ok),
  nets: nets.map((n) => ({ name: n[0], points: n[1].length })),
};
