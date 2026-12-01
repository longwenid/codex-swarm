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
  const checked=await run(["reserve","--jobs",JSON.stringify(batch.pending.map(x=>({eventId:x.eventId,targetId:x.targetId})))]);
  if(!checked.owned)break;
  if(!checked.pending.length)continue;
  const jobs=checked.pending.map(x=>({eventId:x.eventId,targetId:x.targetId,route:x.route,submissionPath:x.submissionPath}));
  const prompt="Swarm 待处理交接（"+jobs.length+" 项）\n"+JSON.stringify(jobs)+"\n先核实交付状态和当前所有权。self 由主控按职责处理。child 由主控直接安排。relay 只将事件和文件路径转给 nextHopId，由其沿直属层级转交，转发本身不记目标 dispatched。由目标的直接负责人决定续用成员或在自然批次另开干净上下文，不把新身份记作旧目标。unresolved 保留 queued 并核实归属。仅实际原生派发到原目标后记 dispatched，目标读取后记 received。确认尚未派发且并发已满时登记 defer，名额释放后 resume-deferred。";
  let status="unknown";
  try{
   const r=await tools.mcp__codex_app__send_message_to_thread({threadId:c.threadId,prompt});
   status=r?.isError?"error":"accepted";
  }catch(_){status="unknown";}
  for(const job of jobs)await run(["mark","--reserved","--event",job.eventId,"--target",job.targetId,"--status",status]);
  notify({wake_bridge:status,eventIds:jobs.map(x=>x.eventId),note:"Accepted is root notification only; native target dispatch/receipt remains separate."});
 }
}catch(e){notify({wake_bridge:"offline",reason:String(e.message||e).slice(0,200)});}
finally{try{await run(["stop"]);}catch(_){}}
