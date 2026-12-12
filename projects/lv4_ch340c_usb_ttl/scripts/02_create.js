// Lv.4 建工程骨架：工程+原理图+页面+PCB+板
const friendlyName = 'Lv4-CH340C串口模块';
const projectName = 'lv4-ch340c-usb-ttl';
const description =
  'Lv.4 分级测试集：USB-C转TTL串口，CH340C内置晶振，USBLC6-2SC6 ESD紧贴接口，ME6211C33 LDO，5V/3.3V电平跳线切换（V3脚联动），TXD/RXD双色指示；2层35x18mm；考察D+/D-差分对规则（短、并行、等长）与ESD布局';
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
