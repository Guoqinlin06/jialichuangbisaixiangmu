// Lv.4 放置器件到原理图（17 个）
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const ctx = { projectId: p.uuid, schematicName: board.schematic.name, pageName: board.schematic.page[0].name };
const LIB = '0819f05c4eef4c71ace90d822a990e87';

// 选料原则：优先立创基础库料（Basic Part）
//   U1 CH340C            C84681                Extended（规格指定型号，基础库无同型）
//   U2 ME6211C33M5G-N    C82942                Extended（3.3V/500mA LDO）
//   D1 USBLC6-2SC6       C2687116              Extended（规格指定 ESD 器件）
//   J1 Type-C 16P        C9900004366           Extended
//   JP1/JP2/J2 PZ254V 排针 C492402/492401/492405 Extended
//   R1/R2 5.1k 0603      C23186                Basic Part
//   R3/R4 470R 0603      C23179                Basic Part
//   C1/C2 10uF 0805      C15850                Basic Part
//   C3/C4 100nF 0603     C14663                Basic Part
//   D2 红 LED 0603       C2286                 Basic Part
//   D3 绿 LED 0603       C72043                Extended（绿光无基础库料）
const parts = [
  ['J1', 'Type-C-TOP',                    120, 300, 0],   // USB-C 输入
  ['D1', 'USBLC6-2SC6',                   300, 300, 0],   // ESD（紧贴接口）
  ['C1', 'CL21A106KAYNNNE_C15850',        300, 440, 0],   // VBUS 10uF
  ['C3', 'CC0603KRX7R9BB104',             300, 180, 0],   // V3 100nF
  ['U1', 'CH340C',                        500, 300, 0],   // USB转串口
  ['C4', 'CC0603KRX7R9BB104',             500, 480, 0],   // VCC 100nF
  ['U2', 'ME6211C33M5G-N',                720, 520, 0],   // 3.3V LDO
  ['C2', 'CL21A106KAYNNNE_C15850',        720, 400, 0],   // 3V3 输出 10uF
  ['R1', '0603WAF5101T5E',                120, 180, 0],   // CC1 5.1k 下拉
  ['R2', '0603WAF5101T5E',                200, 180, 0],   // CC2 5.1k 下拉
  ['JP1', 'PZ254V-11-03P',                880, 560, 0],   // VCC 电平选择 3P
  ['JP2', 'PZ254V-11-02P',                880, 460, 0],   // V3 联动选择 2P
  ['R3', '0603WAF4700T5E',                480, 140, 0],   // TX 灯限流
  ['R4', '0603WAF4700T5E',                480, 70, 0],    // RX 灯限流
  ['D2', 'KT-0603R',                      600, 140, 0],   // TXD 指示（红）
  ['D3', '19-217/GHC-YR1S2/3T',           600, 70, 0],    // RXD 指示（绿）
  ['J2', 'PZ254V-11-06P',                 1020, 300, 0],  // 6P 输出排针
];

const placed = [];
for (const [ref, name, x, y, rotation] of parts) {
  const r = await eda.sch_SourcePrimitiveComponent.add({ ...ctx, libraryUuid: LIB, name, x, y, designator: ref, rotation, mirror: false });
  placed.push({ ref, name, ok: !!r?.ok, id: r?.value?.primitiveId || null, err: r?.error || null });
}
return { ctx, placed, fail: placed.filter((x) => !x.ok).length };
