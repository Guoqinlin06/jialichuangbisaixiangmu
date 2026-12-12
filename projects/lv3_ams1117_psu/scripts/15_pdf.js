// Lv.3 导出 PCB PDF（含丝印层），用于人工/视觉核对
const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const t = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(t);
await eda.dmt_EditorControl.activateDocument(t);
await new Promise((r) => setTimeout(r, 1200));
const f = await eda.pcb_ManufactureData.getPdfFile('lv3_pcb', EPCB_PdfOutputMethod.SINGLE_PAGE_PDF);
if (!f) return { ok: false, err: 'no file' };
const buf = await f.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = '';
for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
const b64 = btoa(bin);
return { ok: true, size: bytes.length, b64 };
