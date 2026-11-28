// @exec: {"yield_time_ms": 1000, "max_output_tokens": 600}
const c=load("swarm_bridge_config");
if(!c) throw Error("Missing scoped bridge configuration");
const owner="host-"+Date.now();
store("swarm_bridge_owner",owner);
const quote=s=>"'"+String(s).replace(/'/g,"'\\''")+"'";
async function run(args){
 let r=await tools.exec_command({cmd:["python3",c.helper,"--workspace",c.workspace,"--thread-id",c.threadId,"--owner",owner,...args].map(quote).join(" "),yield_time_ms:1000,max_output_tokens:3500});
 let out=r.output||"";
 while(r.session_id){r=await tools.write_stdin({session_id:r.session_id,chars:"",yield_time_ms:5000,max_output_tokens:3500});out+=r.output||"";}
 if(r.exit_code!==0) throw Error("Wake bridge helper failed");
 return JSON.parse(out.trim().split("\n").at(-1));
}
text({bridge:"host-cell",status:"starting",threadId:c.threadId,owner,lifecycle:"Heartbeat expires if the host cell stops; no guarantee across application restart."});
await yield_control();
try{
 while(true){
  const batch=await run(["wait","--timeout","4"]);
  if(!batch.owned){notify("Another scoped wake bridge is already running.");break;}
  if(!batch.pending.length)continue;
  const checked=await run(["check","--jobs",JSON.stringify(batch.pending.map(x=>({eventId:x.eventId,targetId:x.targetId})))]);
  if(!checked.owned)break;
  if(!checked.pending.length)continue;
  const jobs=checked.pending.map(x=>({eventId:x.eventId,targetId:x.targetId,targetPath:x.targetPath,submissionPath:x.submissionPath}));
  const prompt="Swarm待处理交接（"+jobs.length+"项）：\n"+JSON.stringify(jobs)+"\n读文件并保持原任务。root自行处理后ack received；其余用native followup_task唤醒已有成员，成功才ack dispatched，接收者读后ack received。并发满保留queued。仅通知accepted不算已派发。勿新建聊天、扩权或自动提及回执；处理后继续。";
  let status="unknown";
  try{
   const r=await tools.mcp__codex_app__send_message_to_thread({threadId:c.threadId,prompt});
   status=r?.isError?"error":"accepted";
  }catch(_){status="unknown";}
  for(const job of jobs)await run(["mark","--event",job.eventId,"--target",job.targetId,"--status",status]);
  notify({wake_bridge:status,eventIds:jobs.map(x=>x.eventId),note:"Accepted is root notification only; native target dispatch/receipt remains separate."});
 }
}catch(e){notify({wake_bridge:"offline",reason:String(e.message||e).slice(0,200)});}
finally{try{await run(["stop"]);}catch(_){}}
