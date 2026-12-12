// 探测制造数据/图片导出接口 + 丝印规则启用状态 + 字符串图元包围盒
{
  const _p = await eda.dmt_Project.getCurrentProjectInfo();
  const _t = await eda.dmt_EditorControl.openDocument(_p.data[0].pcb.uuid);
  await eda.dmt_EditorControl.waitForDocumentReady(_t);
  await eda.dmt_EditorControl.activateDocument(_t);
  await new Promise((r) => setTimeout(r, 600));
}
const out = { mfg: {}, silkRule: null, strings: [] };
const cands = ['getPdfFile', 'getImageFile', 'getGerberFile', 'getPngFile', 'getSvgFile', 'getPhotoFile', 'getSnapshot', 'exportImage'];
for (const n of cands) out.mfg[n] = typeof eda.pcb_ManufactureData[n];
try { out.mfgKeys = Object.keys(eda.pcb_ManufactureData).slice(0, 50); } catch (e) { out.mfgKeys = String(e); }

const cfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const sa = cfg.config['Silkscreen Analysis'];
out.silkRule = Object.keys(sa).map((k) => ({ k, status: sa[k][Object.keys(sa[k])[0]]?.status, unit: sa[k][Object.keys(sa[k])[0]]?.unit }));
out.silkRuleDetail = JSON.parse(JSON.stringify(sa)).constructor === Object ? JSON.stringify(sa).slice(0, 900) : null;

// 丝印字符串图元状态字段
const ids = (await eda.pcb_PrimitiveString.getAllPrimitiveId()) || [];
for (const id of ids.slice(0, 40)) {
  const s = await eda.pcb_PrimitiveString.get(id).catch(() => null);
  if (!s) continue;
  const g = (m) => { try { return s[m] ? s[m]() : null; } catch (e) { return null; } };
  out.strings.push({ id, text: g('getState_Text'), layer: g('getState_Layer'), x: g('getState_X'), y: g('getState_Y'), h: g('getState_Height'), rot: g('getState_Rotation') });
}
out.stringCount = out.strings.length;
return out;
