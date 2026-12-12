// Lv.1 建工程骨架：工程+原理图+页面+PCB+板
const friendlyName = 'Lv1-TypeC供电指示灯';
const projectName = 'lv1-typec-indicator';
const description = 'Lv.1 分级测试集：Type-C取5V，CC1/CC2各5.1k下拉，0.5A自恢复保险丝，0603 LED+330R限流，2层20x15mm';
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
