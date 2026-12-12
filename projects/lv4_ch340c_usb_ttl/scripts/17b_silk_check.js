// 丝印自检：文字包围盒 vs 焊盘 / 板框 / 文字互压
// EDA 的 Silkscreen to Pad 规则表在本环境为空（未配置），故用几何法兜底核对
// 字宽按默认笔画字体估算：w ≈ 0.72 * fontSize / 字符
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 500));
}
const FS = { 'CH340C USB-TTL': 36, 'D+/D-': 26, 'JP1  1-2=5V  2-3=3V3': 26, 'JP2  OPEN=5V SHORT=3V3': 24, 'TXD OUT': 28, 'RXD IN': 28, '5V': 24, '3V3': 28, 'VCC': 28, 'GND': 28, 'TX': 26, 'RX': 26 };
const K = 0.72;

// 焊盘
const comps = await eda.pcb_PrimitiveComponent.get(await eda.pcb_PrimitiveComponent.getAllPrimitiveId());
const pads = [];
for (const c of comps) {
  const ref = c.getState_Designator();
  const rot = ((((c.getState_Rotation?.() || 0) % 180) + 180) % 180);
  for (const q of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || []) {
    const sh = q.pad || []; const a = sh[1] || 0, b = sh[2] != null ? sh[2] : a;
    const hx = (rot === 90 ? b : a) / 2, hy = (rot === 90 ? a : b) / 2;
    pads.push({ who: ref + '.' + q.padNumber, x: +q.x, y: +q.y, ax: Math.max(hx, 1), ay: Math.max(hy, 1) });
  }
}

// 文字
const texts = [];
for (const id of (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || []) {
  const s = await eda.pcb_PrimitiveString.get(id).catch(() => null);
  if (!s || s.getState_Layer() !== 3) continue;
  const txt = s.getState_Text();
  const fs = FS[txt] || 24;
  const w = Math.max(1, String(txt).length * fs * K), h = fs;
  texts.push({ txt, x: s.getState_X(), y: s.getState_Y(), w, h, id });
}

// 1) 文字 vs 焊盘
const hitPad = [];
for (const t of texts) {
  for (const p of pads) {
    const dx = Math.abs(t.x - p.x) - (t.w / 2 + p.ax);
    const dy = Math.abs(t.y - p.y) - (t.h / 2 + p.ay);
    const gap = Math.max(dx, dy);
    if (gap < 6) hitPad.push({ text: t.txt, pad: p.who, gap: +gap.toFixed(1) });
  }
}
// 2) 文字 vs 板框（20..1398 / 20..729）
const outBoard = texts.filter((t) => t.x - t.w / 2 < 22 || t.x + t.w / 2 > 1396 || t.y - t.h / 2 < 22 || t.y + t.h / 2 > 727)
  .map((t) => ({ text: t.txt, box: [+(t.x - t.w / 2).toFixed(0), +(t.y - t.h / 2).toFixed(0), +(t.x + t.w / 2).toFixed(0), +(t.y + t.h / 2).toFixed(0)] }));
// 3) 文字互压
const clash = [];
for (let i = 0; i < texts.length; i++) {
  for (let j = i + 1; j < texts.length; j++) {
    const a = texts[i], b = texts[j];
    const ox = Math.abs(a.x - b.x) - (a.w + b.w) / 2;
    const oy = Math.abs(a.y - b.y) - (a.h + b.h) / 2;
    if (ox < 4 && oy < 4) clash.push({ a: a.txt, b: b.txt, ox: +ox.toFixed(1), oy: +oy.toFixed(1) });
  }
}
// 4) 位号 vs 焊盘（中心点是否落在焊盘内）
const refs = [];
for (const id of (await eda.pcb_PrimitiveAttribute.getAllPrimitiveId()) || []) {
  const a = await eda.pcb_PrimitiveAttribute.get(id).catch(() => null);
  if (!a) continue;
  let key = null; try { key = a.getState_Key(); } catch (e) { }
  if (key !== 'Designator') continue;
  const x = a.getState_X(), y = a.getState_Y();
  for (const p of pads) {
    if (Math.abs(x - p.x) < p.ax + 4 && Math.abs(y - p.y) < p.ay + 4) refs.push({ ref: a.getState_Text(), over: p.who });
  }
}
return { texts: texts.map((t) => ({ txt: t.txt, box: [+(t.x - t.w / 2).toFixed(0), +(t.y - t.h / 2).toFixed(0), +(t.x + t.w / 2).toFixed(0), +(t.y + t.h / 2).toFixed(0)] })), hitPad, outBoard, clash, refsOverPad: refs };
