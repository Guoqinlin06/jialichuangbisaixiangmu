// 布线并读完整日志 + 应用结果
const job = await eda.pcb_Document.startAutoRouting({
  optimization: EPCB_AutoRoutingOptimization.ULTRA_FAST,
  existingPrimitiveMode: EPCB_AutoRoutingExistingPrimitiveMode.REMOVE,
  engineConfig: { layers: [{id:1,dir:'V'},{id:2,dir:'H'}],
    classes: [{name:'DEFAULT', nets:[], width:8, priority:5}] }
});
if (!job?.jobId) throw new Error('start failed');
let status=null; const log=[];
for (let i=0;i<120;i++){
  status=await eda.pcb_Document.getAutoJobStatus(job.jobId);
  if (!status||['completed','failed','canceled'].includes(status.state)) break;
  await new Promise(r=>setTimeout(r,1000));
}
const full = await eda.pcb_Document.getAutoJobLog(job.jobId).catch(e=>({err:String(e)}));
const tracks = await eda.pcb_PrimitiveLine.getAllPrimitiveId().catch(()=>[]);
return { state: status?.state, tracksAfter: tracks.length, full };
