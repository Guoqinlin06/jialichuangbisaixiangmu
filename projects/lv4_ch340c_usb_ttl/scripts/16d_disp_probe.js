const names = ['showNetName', 'setNetNameVisible', 'setNetNameDisplay', 'setDisplayNetName', 'hideNetName',
  'setVisible', 'setLayerVisible', 'setAllNetNameVisible', 'setNetLabelVisible', 'setShowNetName'];
const out = { pcb: {}, ctl: {} };
for (const n of names) { out.pcb[n] = typeof eda.pcb_Document[n]; out.ctl[n] = typeof eda.dmt_EditorControl[n]; }
return out;
