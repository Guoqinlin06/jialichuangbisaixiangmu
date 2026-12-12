const uuid = '570daddc571e460b946445b00ccad0c8';
const r1 = await eda.dmt_Project.deleteProject(uuid);
const all = await eda.dmt_Project.getAllProjectsUuid();
let still = null;
try { still = await eda.dmt_Project.getProjectInfo(uuid); } catch (e) { still = 'ERR:' + String(e); }
return { r1, allCount: Array.isArray(all) ? all.length : all, still };
