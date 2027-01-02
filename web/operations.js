"use strict";
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const dateLabel=stamp=>stamp?new Date(stamp*1000).toLocaleString():"";
const noticeError=e=>{$("notice").textContent=e.message;$("notice").scrollIntoView({block:"nearest"})};
let queueVersion=0, selectedRun=null, watching=null, taskTicket=null, logRequest=0;

function choices(id,rows){
  const field=$(id),before=field.value;
  field.replaceChildren(...rows.map(([value,label])=>new Option(label,value)));
  if(rows.some(([v])=>String(v)===before))field.value=before;
}
function agentChoices(){
  return config.agents.map(a=>[a.name,a.name+" · "+a.profile]);
}
function recipientInfo(){
  const recipient=config.agents.find(a=>a.name===$("recipient").value);
  $("recipientHelp").textContent=recipient?state.tools[recipient.profile]||"Unavailable profile":"";
  choices("reviewer",[["","No review"],...agentChoices().filter(([name])=>name!==recipient?.name)]);
}
function queueView(){
  const tasks=state.tasks||[], names=new Set([...config.agents.map(a=>a.name),...tasks.map(t=>t.name)]);
  choices("recipient",agentChoices());recipientInfo();
  choices("filterAgent",[["","All agents"],...[...names].map(n=>[n,n])]);
  choices("predecessor",[["","None"],...tasks.map(t=>[t.id,"#"+t.id+" · "+t.name])]);
  const open=tasks.filter(t=>t.status!=="done"||t.awaiting||(t.review_of&&!t.verdict)).length;
  $("queueCount").textContent=open||"";
  $("boardSummary").textContent=open+" open · "+(tasks.length-open)+" done";
  drawQueue();
}
function button(text,fn){
  const el=node("button",text);el.type="button";
  el.onclick=async()=>{
    el.disabled=true;
    try{await fn()}catch(e){noticeError(e)}finally{el.disabled=false}
  };
  return el;
}
function disclosure(title,body){
  const details=node("details","");
  details.append(node("summary",title),node("pre",body));
  return details;
}
function drawQueue(){
  const list=$("queue"), who=$("filterAgent").value, filter=$("filterStatus").value;
  list.replaceChildren();
  $("previewQueue").disabled=true;
  if(!state.tasks){list.textContent="Queue unavailable. Check the project database and refresh.";return}
  const tasks=state.tasks.filter(t=>(!who||who===t.name)&&(!filter||filter===t.status));
  const ready=new Map();
  for(const t of tasks){
    const agent=config.agents.find(a=>a.name===t.name);
    if(agent&&agent.profile!=="demo"&&!(t.review_of&&state.local.includes(agent.profile))&&
       t.status==="queued"&&!t.blocked&&!ready.has(t.name))ready.set(t.name,[t,agent]);
  }
  $("previewQueue").disabled=!ready.size||!!watching;
  $("previewQueue").onclick=()=>previewTasks([...ready.values()]).catch(noticeError);
  tasks.sort((a,b)=>Number(a.status==="done")-Number(b.status==="done"));
  for(const t of tasks){
    const row=node("article","","workItem "+t.status);
    const a=config.agents.find(agent=>agent.name===t.name);
    const head=node("div","","itemHead");
    const flag=t.blocked?"Waiting for #"+t.predecessor:t.awaiting?"Review #"+t.awaiting:
      t.verdict?"Verdict · "+t.verdict:t.review_of&&t.status==="done"?"Needs verdict":t.status;
    head.append(node("small","#"+t.id+" · "+t.priority,"priority "+t.priority),node("b",t.name),
                node("small",flag,"tag"));
    row.append(head,node("p",t.task));
    if(t.reviewer)row.append(node("small","Review → "+t.reviewer));
    if(t.error)row.append(disclosure("Previous attempt failed",t.error));
    if(t.note)row.append(node("p",t.note));
    if(t.result)row.append(disclosure("Result",t.result));
    const actions=node("div","","actions");
    const base={name:t.name,id:t.id,version:t.version};
    const update=(action,fields={})=>changeTask({...base,action,...fields});
    if(t.status==="queued"){
      if(!t.blocked){
        if(t.review_of&&a&&state.local.includes(a.profile))actions.append(node("small","Review manually or configure a CLI."));
        else if(a&&a.profile!=="demo")actions.append(button("Preview · "+a.profile,()=>previewTasks([[t,a]])));
        else actions.append(node("small","Assign a working profile to run this task."));
        actions.append(button("Claim",()=>update("claim")));
      }
      const others=agentChoices().filter(([n])=>n!==t.name&&n!==t.reviewer);
      if(others.length&&!t.review_of){
        const move=node("select","");
        move.setAttribute("aria-label","Reassign task "+t.id);
        move.append(new Option("Reassign…",""),...others.map(([v,label])=>new Option(label,v)));
        move.onchange=()=>{if(move.value)update("reassign",{target:move.value}).catch(noticeError)};
        actions.append(move);
      }
    }
    if(t.status==="claimed"){
      if(t.run){
        actions.append(button("Open run",()=>{selectedRun=t.run;location.hash="runsLog"}));
        actions.append(button("Recover claim",()=>{
          if(confirm("Only recover an interrupted run. Check for remaining tools and partial files first. Release this claim?"))return update("recover");
        }));
      }else{
        actions.append(button("Complete",()=>{
          const result=prompt("What did "+t.name+" finish? Include the evidence.");
          if(result?.trim())return update("done",{result});
        }),button("Release",()=>update("release")));
      }
    }
    if(t.review_of&&!t.verdict&&!t.run){
      actions.append(button("Approve",()=>{
        if(confirm("Approve task #"+t.review_of+" and unblock dependent work?"))return update("pass")
      }),button("Return for changes",()=>{
        const result=prompt("What needs to change on task #"+t.review_of+"?");
        if(result?.trim())return update("fail",{result})
      }));
    }
    const trail=node("pre","");trail.hidden=true;
    actions.append(button("Activity",async()=>{
      if(!trail.hidden){trail.hidden=true;return}
      const {events}=await request("events",{id:t.id});
      trail.textContent=events.map(e=>dateLabel(e.stamp)+"  "+e.agent+" · "+e.action+" "+e.note).join("\n")||"No events recorded.";
      trail.hidden=false;
    }));
    row.append(actions,trail);list.append(row);
  }
  if(!tasks.length)list.textContent=state.tasks.length?"No matching tasks.":"Queue a task here or send one with bus.py.";
}
async function refreshTasks(){
  const version=++queueVersion;
  try{
    const data=await request("queue",{});
    if(version===queueVersion){state.tasks=data.tasks;queueView()}
  }catch(e){noticeError(e)}
}
async function changeTask(fields){
  const data=await request("task",fields);
  queueVersion++;state.tasks=data.tasks;queueView();
}
$("recipient").onchange=recipientInfo;
$("filterAgent").onchange=$("filterStatus").onchange=drawQueue;
$("refresh").onclick=refreshTasks;
$("dispatch").onsubmit=async e=>{
  e.preventDefault();
  const submit=e.currentTarget.querySelector("button");
  const task=$("assignment").value;
  submit.disabled=true;
  try{
    await changeTask({action:"send",name:$("recipient").value,task,priority:$("priority").value,
      after:Number($("predecessor").value)||null,reviewer:$("reviewer").value||null});
    if($("assignment").value===task){
      $("assignment").value=$("predecessor").value=$("reviewer").value="";
      $("priority").value="normal";
    }
    $("filterAgent").value=$("filterStatus").value="";drawQueue();
    $("notice").textContent="Task queued. No process has started.";
  }catch(e){noticeError(e)}finally{submit.disabled=false}
};
async function previewTasks(pairs){
  if(busy||watching)throw Error("Wait for the current operation to finish. You can still add and claim tasks.");
  const items=pairs.map(([t,a])=>({id:t.id,version:t.version,agent:{name:a.name,profile:a.profile}}));
  const plan=await request("task-preview",{items,parallel:config.parallel,timeout:config.timeout});
  reset();
  taskTicket=plan.ticket;
  $("jobTitle").textContent=items.length===1?"One queued job":items.length+" queued jobs";
  $("taskCommand").textContent=plan.results.map((r,i)=>"#"+items[i].id+" · "+r.name+" / "+items[i].agent.profile+"\n"+r.command+"\n"+r.detail).join("\n\n");
  $("taskWarning").textContent=Math.min(config.parallel,items.length)+" at once · "+config.timeout+"s timeout. "+
    (items.some(item=>!state.local.includes(item.agent.profile))?"Custom or AI profiles may incur costs. Review each command.":"Local inspections.")+
    " "+quotaText(plan.warnings);
  $("dispatchRun").disabled=false;
  $("taskDialog").showModal();
}
$("closeTask").onclick=()=>$("taskDialog").close();
$("dispatchRun").onclick=async()=>{
  $("dispatchRun").disabled=true;
  try{
    const {id}=await request("start",{ticket:taskTicket});
    selectedRun=id;watchJob(id);location.hash="runsLog";
  }catch(e){noticeError(e);refreshTasks()}
  finally{$("taskDialog").close()}
};

function showJob(job,active){
  const output=$("runOutput");
  const title=job.task_id?"Task #"+job.task_id:job.task_ids?.length?"Tasks #"+job.task_ids.join(", #"):"Fleet run";
  const label=!active&&!job.ended?"No final receipt":job.status;
  const heading=node("div","","line");
  heading.append(node("h2",title),node("small",label,"tag "+job.status));
  output.replaceChildren(heading,node("small",dateLabel(job.started)+" · "+job.id));
  if(job.error)output.append(node("p",job.error,"failed"));
  job.results.forEach((result,i)=>{
    const row=node("article","","workItem");
    const live=job.live[result.name];
    const head=node("div","","itemHead");
    head.append(node("b",result.name),node("small",job.profiles[i]),
                node("small",live?"PID "+live.pid:result.status,"tag "+result.status));
    const timing=live?Math.max(0,Date.now()/1000-live.started).toFixed(1)+"s":(result.seconds??"–")+"s";
    row.append(head,node("small",timing+" · "+job.attempts[i]+" finished · "+job.remaining[i]+" remaining"),
               node("pre",live?live.output||"Waiting for output…":result.detail));
    if(!active)row.append(disclosure("Command",result.command));
    output.append(row);
  });
  if(!active && job.history.length>job.results.length){
    output.append(node("h2","Attempts"));
    for(const entry of job.history)output.append(disclosure(entry.name+" · "+entry.attempt+" · "+entry.status,entry.detail));
  }
}
async function refreshRuns(){
  const seq=++logRequest;
  try{
    const {runs,active}=await request("runs",{});
    if(seq!==logRequest)return;
    const list=$("recentRuns");list.replaceChildren();
    if(!runs.length){list.textContent="No recorded runs yet.";$("runOutput").replaceChildren();return}
    if(!runs.some(r=>r.id===selectedRun))selectedRun=active||runs[0].id;
    for(const r of runs){
      const entry=button("",()=>{selectedRun=r.id;return refreshRuns()});
      entry.setAttribute("aria-pressed",r.id===selectedRun);
      const label=!r.ended&&r.id!==active?"Check status":r.status;
      entry.append(node("small",dateLabel(r.started)+" · "+label),node("b",r.names.join(", ")||"Unreadable run"));
      list.append(entry);
    }
    const selected=runs.find(r=>r.id===selectedRun);
    if(selected?.status==="unreadable"){
      $("runOutput").textContent="This run record is unreadable. Check the project's .agent-bus/runs folder.";
      return;
    }
    const data=await request("job",{id:selectedRun});
    if(seq===logRequest)showJob(data.job,data.active);
    if(active && !watching)watchJob(active);
  }catch(e){noticeError(e)}
}
$("refreshRuns").onclick=refreshRuns;
async function follow(id,deck=false){
  watching=id;selectedRun=id;
  $("running").hidden=false;
  $("stopLoop").disabled=$("cancelJob").disabled=false;
  $("progress").textContent="Running…";
  $("notice").textContent="";
  async function halt(cancel){
    if(cancel&&!confirm("Cancel active processes? Check partial changes before retrying."))return;
    try{
      await request("halt",{id,cancel});
      $("stopLoop").disabled=true;
      if(cancel)$("cancelJob").disabled=true;
      $("progress").textContent=cancel?"Cancelling…":"Finishing active batch…";
    }catch(e){noticeError(e)}
  }
  $("stopLoop").onclick=()=>halt(false);
  $("cancelJob").onclick=()=>halt(true);
  try{
    while(true){
      const {job,counts,active}=await request("job",{id,summary:true});
      state.counts=counts;
      if(!$("runsLog").hidden && selectedRun===id)showJob(job,active);
      if(deck&&(!active||job.attempts.join()!==attempts.join())){results=job.results;attempts=job.attempts;roster()}
      if(!active){
        info();await refreshTasks();
        if(!$("runsLog").hidden)await refreshRuns();
        if(job.error)throw Error(job.error);
        const ok=job.results.filter(r=>r.status==="ok").length;
        return (job.status==="stopped"?"Repeats stopped. ":job.status==="cancelled"?"Run cancelled. ":"")+
          ok+" of "+job.results.length+" agents completed successfully on their last attempt.";
      }
      const remaining=job.remaining.reduce((x,y)=>x+y,0);
      $("stopLoop").hidden=job.status!=="waiting"&&remaining<=job.results.length;
      if(!$("stopLoop").disabled)$("progress").textContent=job.status==="waiting"?
        remaining+" remaining · Next run in "+Math.max(0,Math.ceil(job.due-Date.now()/1000))+"s":
        "Running · "+(Object.keys(job.live).join(", ")||"Preparing agents");
      await pause(document.hidden?3000:job.status==="waiting"?1000:450);
    }
  }finally{watching=null;$("running").hidden=true;queueView();readLimits()}
}
function watchJob(id){
  follow(id).then(message=>$("notice").textContent=message).catch(noticeError);
}
async function runBatch(){
  const plan=ticket;ticket=null;
  const {id}=await request("start",{ticket:plan});
  return follow(id,true);
}
$("shutdown").onclick=async()=>{
  if(!confirm("Stop this local server? Unsaved edits in open tabs will be lost."))return;
  try{
    await request("shutdown",{confirm:true});
    const main=node("main","","wrap");
    main.append(node("h1","Server stopped"),node("p","You can close the tab. Reopen Agent Bus to start another project."));
    document.body.replaceChildren(main);
  }catch(e){noticeError(e)}
};
let teamData;
function teamList(names){
  choices("teamList",names.length?names.map(n=>[n,n]):[["","No named teams yet"]]);
  $("loadTeam").disabled=!names.length;
}
$("manageTeams").onclick=async()=>{
  try{
    teamData=await request("teams",{});
    teamList(teamData.names);
    $("reviewTeam").disabled=!teamData.review;
    $("cliNames").textContent=teamData.review?
      [...new Set(teamData.review.agents.map(a=>a.profile))].join(" + ")+" · 3 read-only missions":
      "Restart with --discover and a supported CLI";
    $("teamTools").textContent=teamData.review?
      "AI profiles may send project data and use credits. Pick a trusted project.":"Use Configure to select a custom profile.";
    $("teamMessage").textContent="";
    $("teams").showModal();
  }catch(e){noticeError(e)}
};
$("closeTeams").onclick=()=>$("teams").close();
function loadCrew(crew){
  if(!confirm("Replace the current unsaved deck?"))return;
  config=structuredClone(crew);current=0;arranging=false;
  $("teams").close();edit();reset();queueView();
  $("notice").textContent="Team loaded. Review missions and profiles before running.";
}
$("localTeam").onclick=()=>loadCrew(teamData.local);
$("reviewTeam").onclick=()=>loadCrew(teamData.review);
$("loadTeam").onclick=async()=>{
  try{loadCrew((await request("load-team",{name:$("teamList").value})).config)}
  catch(e){$("teamMessage").textContent=e.message}
};
$("saveTeam").onclick=async()=>{
  const name=$("teamName").value.trim();
  const replace=teamData.names.includes(name.toLowerCase());
  if(replace&&!confirm("Replace the team named "+name+"?"))return;
  try{
    const data=await request("save-team",{name,config,replace});
    teamData.names=data.names;teamList(data.names);$("teamList").value=name.toLowerCase();
    $("teamMessage").textContent="Saved to this project's teams. Your startup deck is unchanged.";
  }catch(e){$("teamMessage").textContent=e.message}
};
