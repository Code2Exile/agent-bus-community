"use strict";
let current=0, pendingItem;
const currentAgent=()=>config.agents[current];
const intervalLabel=s=>s<60?s+"s":s/60+"m";
function cadence(a) {
  return (a.runs??1)===1?"Once":a.runs+" × / "+intervalLabel(a.interval??180);
}
function scheduleHint(){
  const a=currentAgent();
  $("interval").disabled=(a.runs??1)===1;
  $("loopHelp").textContent=$("interval").disabled ? "One run. Set 2–20 to repeat." :
    "Repeats after successful runs only. Keep the tab open. Stop repeats at any time.";
  $("quickAdd").disabled=config.agents.length>=crewLimit;
  $("quickRemove").disabled=config.agents.length===1;
}
function quickSetup(){
  current=Math.min(current,config.agents.length-1);
  const a=currentAgent();
  $("pick").replaceChildren(...config.agents.map((agent,i)=>new Option(agent.name||"Unnamed",String(i))));
  $("pick").value=String(current);
  $("quickProfile").replaceChildren(...[...new Set([...state.profiles,a.profile])].map(p=>new Option(p,p)));
  $("quickProfile").value=a.profile;
  $("selectedArt").replaceChildren(portrait(a,"idle"),node("h2",a.name),node("small",units[unit(a)-1]));
  $("prompt").value=a.task;
  $("runs").value=a.runs??1;
  $("interval").value=a.interval??180;
  scheduleHint();
}
function mode(advanced){
  $("advanced").hidden=!advanced;
  $("simple").hidden=advanced;
  $("simpleMode").setAttribute("aria-pressed",String(!advanced));
  $("advancedMode").setAttribute("aria-pressed",String(advanced));
  edit();
}
$("simpleMode").onclick=()=>mode(false);
$("advancedMode").onclick=()=>mode(true);
$("pick").onchange=()=>{current=Number($("pick").value);quickSetup()};
$("quickAdd").onclick=()=>{
  $("add").click();current=config.agents.length-1;quickSetup();$("prompt").focus();
};
$("quickRemove").onclick=()=>{
  config.agents.splice(current,1); edit();reset();
};
for(const [id,key] of [["prompt","task"],["quickProfile","profile"],["runs","runs"],["interval","interval"]]){
  $(id).oninput=()=>{
    currentAgent()[key]=["runs","interval"].includes(key)?Number($(id).value):$(id).value;
    scheduleHint();reset();
  };
}
function inspect(entry){
  pendingItem=entry;
  $("entryName").value=entry.name;
  $("sample").textContent=entry.task;
  $("timing").textContent=cadence(entry)+" · "+entry.task.length+" characters";
  $("libraryError").textContent="";
}
function library(entry,fromShelf=false){
  $("entries").replaceChildren(...state.library.map((item,i)=>new Option(item.name,i)));
  $("entries").hidden=!fromShelf;
  $("keep").hidden=fromShelf;
  $("entryName").parentElement.hidden=fromShelf;
  $("use").hidden=fromShelf&&!state.library.length;
  inspect(entry||{name:"",task:"Your library is empty. Import a skill or save a loop to get started."});
  $("library").showModal();
}
$("entries").onchange=()=>inspect(state.library[Number($("entries").value)]);
$("shelf").onclick=()=>library(state.library[0],true);
$("store").onclick=()=>{
  const a=currentAgent();
  library({name:a.name,task:a.task,runs:a.runs??1,interval:a.interval??180});
};
$("importSkill").onclick=()=>$("skillFile").click();
$("skillFile").onchange=async()=>{
  const file=$("skillFile").files[0];
  if(!file)return;
  $("skillFile").value="";
  try{
    if(!/\.(md|txt)$/i.test(file.name)||file.size>40000)throw Error("Choose a Markdown or text file of up to 8000 characters.");
    const source=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer()).replace(/\r\n?/g,"\n");
    const header=source.match(/^---\n([\s\S]*?)\n---(?:\n|$)/);
    const title=header?.[1].match(/^name:\s*(.+)$/m)?.[1]?.trim().replace(/^["']|["']$/g,"");
    const task=source.slice(header?.[0].length||0).trim();
    if(!task||task.includes("\0")||task.length>8000)throw Error("Use 1–8000 characters of instructions. No text was imported.");
    library({name:title||file.name.replace(/\.[^.]+$/,""),task,runs:1,interval:180});
  }catch(e){$("notice").textContent=e.message;$("notice").scrollIntoView()}
};
$("library").querySelector(".dismiss").onclick=()=>$("library").close();
$("keep").onclick=async()=>{
  const name=$("entryName").value.trim();
  const exists=state.library.some(x=>x.name.toLowerCase()===name.toLowerCase());
  if(exists&&!confirm("Replace “"+name+"” in this project's library?"))return;
  $("keep").disabled=true;
  try{
    const data=await request("library",{...pendingItem,name,replace:exists});
    state.library=data.library;
    $("libraryError").textContent="Saved to this project. Apply to use it now.";
  }catch(e){$("libraryError").textContent=e.message}
  finally{$("keep").disabled=false}
};
$("use").onclick=()=>{
  const {task,runs,interval}=pendingItem;
  Object.assign(currentAgent(),{task,runs,interval});
  $("library").close();edit();reset();$("prompt").focus();
};
function decorate(row,a,attempt){
  const rail=node("div","","rail");
  const button=node("button","Skills & loops");
  button.onclick=()=>{
    current=config.agents.indexOf(a);mode(false);location.hash="configure";
  };
  rail.append(button,node("span",attempt?attempt+" / "+(a.runs??1)+" runs":cadence(a)));
  row.append(rail);
  if(busy)row.querySelectorAll("button").forEach(el=>el.disabled=true);
  if(!matchMedia("(hover:hover) and (prefers-reduced-motion:no-preference)").matches)return;
  const neutral=()=>{for(const k of ["rx","ry","dx","dy","light"])row.style.removeProperty("--"+k)};
  row.onpointerleave=neutral;
  row.onpointermove=e=>{
    const rect=row.getBoundingClientRect();
    const x=(e.clientX-rect.left)/rect.width-.5, y=(e.clientY-rect.top)/rect.height-.5;
    for(const [key,value] of Object.entries({rx:-y*5+"deg",ry:x*7+"deg",dx:x*12+"px",dy:y*9+"px",light:50+x*85+"%"}))
      row.style.setProperty("--"+key,value);
  };
}
async function runBatch(){
  let key=ticket, stop=false, wake;
  ticket=null;
  const multiple=(subset||config.agents).some(a=>a.runs>1);
  $("running").hidden=!multiple;
  $("stopLoop").disabled=false;
  $("stopLoop").onclick=()=>{
    stop=true;$("stopLoop").disabled=true;$("progress").textContent="Stopping after the active batch…";wake?.();
  };
  try{
    while(key){
      $("progress").textContent="Running agents…";
      const data=await request("run",{ticket:key});
      results=data.results;attempts=data.attempts;state.counts=data.counts;
      info();roster();key=data.ticket;
      if(!key)break;
      $("notice").textContent="";
      const end=Date.now()+data.wait;
      while(!stop&&Date.now()<end){
        const left=end-Date.now();
        $("progress").textContent=data.remaining.reduce((x,y)=>x+y,0)+" remaining · Next run in "+Math.ceil(left/1000)+"s";
        await new Promise(resolve=>{wake=resolve;setTimeout(resolve,Math.min(left,1000))});
      }
      if(stop){await request("cancel",{ticket:key});break}
    }
    const ok=results.filter(r=>r.status==="ok").length;
    return (stop?"Repeats stopped. ":"")+ok+" of "+results.length+" agents completed successfully on their last attempt.";
  }finally{$("running").hidden=true}
}
