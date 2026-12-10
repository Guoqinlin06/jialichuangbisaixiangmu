// 从当前 EDA 会话导出制造包内容（base64 返回，绕过 CLI 无文件对话框限制）。
// 用法：lceda-pro invoke --session <id> --code-file probe/export_manufacturing.js
// 返回：{ok:true, files:{Gerber.zip:"<base64>", ...}}
const result = { ok: true, files: {}, errors: [] };

async function toB64(blob, name) {
  if (!blob) { result.errors.push({ name, error: 'empty blob' }); return; }
  try {
    const buf = blob.arrayBuffer ? await blob.arrayBuffer() : await blob;
    const bytes = new Uint8Array(buf);
    let s = '';
    for (let i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    result.files[name] = btoa(s);
  } catch (e) {
    result.errors.push({ name, error: String(e && e.stack || e) });
  }
}

try {
  const g = await eda.pcb_ManufactureData.getGerberFile({ fileName: 'offline_export' });
  await toB64(g, 'Gerber.zip');
} catch (e) { result.errors.push({ name: 'Gerber.zip', error: String(e && e.stack || e) }); }

try {
  const n = await eda.pcb_ManufactureData.getNetlistFile({});
  await toB64(n, 'Netlist.enet');
} catch (e) { result.errors.push({ name: 'Netlist.enet', error: String(e && e.stack || e) }); }

if (!Object.keys(result.files).length) result.ok = false;
return result;
