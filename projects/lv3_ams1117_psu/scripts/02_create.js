// Lv.3 建工程骨架：工程+原理图+页面+PCB+板
const friendlyName = 'Lv3-AMS1117电源模块';
const projectName = 'lv3-ams1117-psu';
const description =
  'Lv.3 分级测试集：5V输入转3.3V，SS34防反接，输入10uF/输出22uF，电源指示LED；2层25x20mm；考察大电流线宽、SOT-223散热焊盘铺铜与散热过孔、功耗估算与压差余量陷阱';
const uuid = await eda.dmt_Project.createProject(friendlyName, projectName, undefined, undefined, description, undefined, EDMT_ProjectFileFormat.EPRJ3);
if (!uuid) throw new Error('createProject failed');
const opened = await eda.dmt_Project.openProject(uuid);
if (opened === false) throw new Error('openProject failed');
await eda.dmt_Project.waitForReady();
const schUuid = await eda.dmt_Schematic.createSchematic();
const pageUuid = await eda.dmt_Schematic.createSchematicPage(schUuid);
const pcbUuid = await eda.dmt_Pcb.createPcb();
const boardName = await eda.dmt_Board.createBoard(schUuid, pcbUuid);
await eda.dmt_Project.waitForReady();
const info = await eda.dmt_Project.getCurrentProjectInfo();
return { uuid, friendlyName, projectName, board: boardName, schematic: schUuid, page: pageUuid, pcb: pcbUuid, info: { uuid: info.uuid, friendlyName: info.friendlyName, dataLen: info.data?.length } };
