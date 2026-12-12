// Lv.2 建工程骨架
const uuid = await eda.dmt_Project.createProject('Lv2-NE555双闪灯','lv2-ne555-flasher',undefined,undefined,
  'Lv.2 分级测试：NE555无稳态1Hz双闪，R1=R2=47k C=10uF,f=1.44/((R1+2R2)C)=1.021Hz误差2.1%; CTRL接10nF RESET接VCC; 两LED交替; 2层30x20mm',
  undefined, EDMT_ProjectFileFormat.EPRJ3);
if(!uuid) throw new Error('create failed');
await eda.dmt_Project.openProject(uuid);
await eda.dmt_Project.waitForReady();
const sch=await eda.dmt_Schematic.createSchematic();
const page=await eda.dmt_Schematic.createSchematicPage(sch);
const pcb=await eda.dmt_Pcb.createPcb();
const board=await eda.dmt_Board.createBoard(sch,pcb);
await eda.dmt_Project.waitForReady();
return {uuid,sch,page,pcb,board};
