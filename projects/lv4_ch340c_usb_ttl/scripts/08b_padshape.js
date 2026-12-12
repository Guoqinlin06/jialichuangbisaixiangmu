const p = await eda.dmt_Project.getCurrentProjectInfo();
const board = p.data[0];
const tab = await eda.dmt_EditorControl.openDocument(board.pcb.uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tab);
await eda.dmt_EditorControl.activateDocument(tab);
await new Promise((r) => setTimeout(r, 800));
const ids = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
const comps = await eda.pcb_PrimitiveComponent.get(ids);
const c = comps.find((x) => x.getState_Designator() === 'C1');
const ps = (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId())) || [];
const p0 = ps[0];
const keys = [];
for (const k in p0) keys.push(k);
let proto = [];
let o = p0;
while (o) { for (const k of Object.getOwnPropertyNames(o)) if (!proto.includes(k)) proto.push(k); o = Object.getPrototypeOf(o); if (o === Object.prototype) break; }
return { keys, proto, sample: { num: p0.padNumber, net: p0.net, x: p0.x, y: p0.y } };
