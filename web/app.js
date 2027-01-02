"use strict";
const $ = id => document.getElementById(id);
const token = document.querySelector("meta[name=bus]").content;
let state, config, ticket, results = [], busy = false, subset, attempts=[];
function node(tag, text, cls="") {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  return el;
}
async function request(path, body) {
  const res = await fetch("/"+path, {
    headers: {"X-Bus":token, "Content-Type":"application/json"},
    method: body ? "POST" : "GET", body:JSON.stringify(body)
  });
  const data = await res.json();
  if (!res.ok) throw Error(data.error || "Refresh the page and try again.");
  return data;
}
function route() {
  const id = ["deploy","configure","tasks","resources","runsLog","limits"].includes(location.hash.slice(1))
    ? location.hash.slice(1) : "deploy";
  if (state && id==="resources") info(); document.querySelectorAll("section").forEach(s => s.hidden = s.id !== id);
  document.querySelectorAll("nav a").forEach(a => {
    if (a.hash === "#"+id) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
  if(state && id==="tasks"){queueView();refreshTasks()}
  if(state && id==="runsLog")refreshRuns();
  if(state && id==="limits")readLimits();
}
const units=["Circuit","Forge","Violet","Titan","Pulse","Atlas","Onyx","Nova"];
function unit(a) {
  return Number.isInteger(a.robot) && a.robot>=1 && a.robot<=8 ?
    a.robot : config.agents.indexOf(a)%units.length+1;
}
function portrait(a, pose) {
  const button=node("button","","portrait unit"+unit(a)+" "+pose);
  button.type="button";button.append(node("span","","visor"));
  button.setAttribute("aria-label","Choose robot for "+a.name);
  button.title="Choose robot";
  button.onclick=()=>hangar(a);
  return button;
}
function hangar(a) {
  let choice=unit(a);
  $("unitName").textContent=a.name;
  const orbit=$("orbit");
  orbit.replaceChildren($("center"));
  function select(index) {
    choice=index;
    $("center").className="unit"+index;
    $("unitInfo").textContent=units[index-1]+"  /  "+a.profile;
    orbit.querySelectorAll("button").forEach((el,i)=>el.setAttribute("aria-pressed",i+1===index));
  }
  units.forEach((name,i)=>{
    const button=node("button","","unit"+(i+1));
    button.setAttribute("aria-label",name);
    button.title=name;
    button.onclick=()=>select(i+1);
    orbit.append(button);
  });
  select(choice);
  $("apply").onclick=()=>{
    a.robot=choice;
    $("focus").close();
    edit();roster();
    if(!$("configure").hidden && !$("simple").hidden) {
      $("selectedArt").querySelector("button").focus();
      return;
    }
    const card=$("deploy").hidden ? $("editor") : $("roster");
    card.querySelectorAll(".portrait")[(card===$("editor")?config.agents:subset||config.agents).indexOf(a)]?.focus();
  };
  $("focus").showModal();
}
$("close").onclick=()=>$("focus").close();
const parked=new Set();
function roster() {
  $("run").textContent = subset ? "Run selected →" : "Run fleet →";
  const agents = subset || config.agents;
  const count=agents.length-parked.size;
  $("summary").textContent=count+(count===1?" robot":" robots")+" on board";
  $("restore").textContent=subset||parked.size?"Show full crew":"Choose crew";
  $("restore").hidden=!results.length && !parked.size;
  $("preview").disabled=busy || !count;
  crewControls();
  $("roster").replaceChildren();
  $("manifest").hidden=$("inspect").hidden=!results.length;
  $("commands").replaceChildren();
  agents.forEach((a,i) => {
    const row = node("div","","row"), label = node("div",""), r = results[i];
    label.className="plate";
    label.append(node("b",a.name),node("small",a.profile));
    const status = r?.status || "draft";
    row.classList.add("unit"+unit(a));
    const top=node("div","","top");
    const badge=node("span",({ok:"Complete",missing:"Unavailable",timeout:"Timed out"})[status]||status,"status "+status);
    top.append(node("span","UNIT "+String(config.agents.indexOf(a)+1).padStart(2,"0"),"num"));
    if(r) top.append(badge);
    else {
      const on=!parked.has(a);
      const toggle=node("button",on?"On board":"Parked","status board");
      toggle.setAttribute("aria-label","Include "+a.name);
      toggle.setAttribute("aria-pressed",String(on));
      toggle.onclick=()=>{
        if(on) parked.add(a); else parked.delete(a);
        roster();
        $("roster").querySelectorAll(".board")[i].focus({preventScroll:true});
      };
      row.classList.toggle("parked",!on);
      top.append(toggle);
    }
    const windowButton=portrait(a,!r?"idle":ticket?"readyPose":"activePose");
    const bezel=node("span","","bezel");
    bezel.setAttribute("aria-hidden","true");
    windowButton.append(bezel);
    const description=state.local.includes(a.profile)?({"local-map":"Inventory files","local-check":"Check Python & JSON","local-find":"Find text"})[a.profile]:null;
    row.append(top,windowButton,label,node("span",description?description+" · "+a.task:a.task,"task"));
    decorate(row,a,attempts[i]);
    styleMember(row,a,i);
    if (r) $("commands").append(node("h2",a.name),node("pre",r.command+"\n"+r.detail));
    $("roster").append(row);
  });
  if(arranging && config.agents.length<crewLimit) addSlot();
  const external=agents.some(a=>!parked.has(a)&&!state.local.includes(a.profile)&&a.profile!=="demo");
  $("hint").textContent = ticket ? "Only ready robots will run. Review run details first." :
    external ? "Custom or AI profiles · Review permissions and costs." :
    agents.every(a=>a.profile==="demo")?"Legacy demo · Counts entries only.":
    "Local inspections · Read-only, no AI calls.";
  if (results.some(r=>r.status==="timeout")) $("hint").textContent="Check run details for unfinished work before retrying.";
  $("retry").hidden = !!ticket || !results.some(r => r.status !== "ok");
  $("preview").textContent = subset ? "Preview full fleet" : parked.size ? "Preview selected" : "Preview";
  if(!count) $("hint").textContent="Choose at least one robot to preview.";
  const total=agents.filter(a=>!parked.has(a)).reduce((n,a)=>n+(a.runs??1),0);
  if(total>count) $("hint").textContent+=" Up to "+total+" runs. Keep the server running.";
  if(ticket && external) $("hint").textContent+=" Costs may apply.";
  $("run").disabled = busy || !ticket || !results.some(r=>r.status==="ready");
}
$("inspect").onclick=()=>{
  $("manifest").open=true;
  requestAnimationFrame(()=>$("manifest").querySelector("summary").focus());
};
function reset() {
  quotaPreview([]);
  // Edits invalidate the preview, but keep the user's exclusions by identity.
  for (const agent of parked) if (!config.agents.includes(agent)) parked.delete(agent);
  $("manifest").open=false;
  attempts=[]; results = []; subset = ticket = null;
  $("notice").textContent = "";
  roster();
}
function edit() {
  config.agents.forEach(a=>{a.robot=unit(a)});
  $("editor").replaceChildren();
  config.agents.forEach((a,i)=>{
    const row=node("div","","fields unit"+unit(a));
    row.append(portrait(a,"idle"));
    for (const key of ["name","profile","task"]) {
      const label=node("label",key[0].toUpperCase()+key.slice(1));
      const field=node(key==="profile"?"select":key==="task"?"textarea":"input","");
      if (key==="profile") {
        for (const p of new Set([...state.profiles,a.profile])) field.add(new Option(p,p));
      }
      field.value=a[key];
      field.oninput=()=>{a[key]=field.value;reset()};
      label.append(field);row.append(label);
    }
    const remove=node("button","Remove");
    remove.disabled=config.agents.length===1;
    remove.onclick=()=>{config.agents.splice(i,1); edit();reset()};
    row.append(remove);$("editor").append(row);
  });
  quickSetup();
  $("add").disabled=config.agents.length>=crewLimit;
  for (const key of ["parallel","timeout"]) {
    $(key).value=config[key];
    $(key).oninput=()=>{config[key]=Number($(key).value);reset()};
  }
}
function info() {
  const counts=state.counts;
  const total=Object.values(counts).reduce((a,b)=>a+b,0);
  const names={ok:"Completed",failed:"Failed",timeout:"Timed out",missing:"Unavailable",cancelled:"Cancelled"};
  function dial(label,value,max,key){
    const gauge=node("div","","dial dial-"+key);
    const meter=node("meter","");
    meter.max=Math.max(1,max);
    meter.value=value;
    meter.setAttribute("aria-label",label);
    gauge.append(node("span",label),node("b",String(value)),meter);
    return gauge;
  }
  $("metrics").replaceChildren(dial("At once",Math.min(config.parallel,config.agents.length),config.agents.length,"capacity"),
    ...Object.entries(counts).map(([k,v])=>dial(names[k],v,total,k)));
  $("profiles").textContent=state.profiles.join("   ·   ");
  queueView();
}
async function action(message, fn) {
  if (busy) return;
  const origin=document.activeElement; busy=true;
  $("notice").textContent=message; if(config) $("notice").scrollIntoView({block:"nearest"});
  const controls=config?[...document.querySelectorAll(":is(#deploy,#configure) :is(button,input,textarea,select)")].filter(e=>!e.disabled):[];
  controls.forEach(e=>e.disabled=true);
  try { $("notice").textContent=await fn() || ""; }
  catch(e) {ticket=null; $("notice").textContent=e.message;}
  finally {
    busy=false;controls.forEach(e=>e.disabled=false);
    if(config){roster();scheduleHint();$("add").disabled=config.agents.length>=crewLimit;}
    const notice=$("notice");
    if (notice.textContent && !["BODY","A"].includes(origin.tagName)) {
      notice.tabIndex=-1;
      notice.focus({preventScroll:true});
      notice.scrollIntoView({block:"start"});
    } else if(origin.tagName==="BUTTON") origin.focus();
  }
}
function preview(agents) {
  arranging=false;
  action("Checking the crew…",async()=>{
    reset();
    const plan=await request("preview",{...config,agents:agents||config.agents});
    parked.clear();
    subset=agents;
    results=plan.results;ticket=plan.ticket;
    quotaPreview(plan.warnings);
    return "Preview only. Nothing has started.";
  });
}
$("restore").onclick=()=>{parked.clear();reset()};
$("preview").onclick=()=>preview(parked.size?config.agents.filter(a=>!parked.has(a)):null);
$("retry").onclick=()=>preview((subset||config.agents).filter((a,i)=>results[i].status!=="ok"));
$("run").onclick=()=>action("Running fleet…",async()=>{
  return runBatch();
});
$("save").onclick=()=>{
  if(confirm("Save this fleet and replace any existing project draft?")) action("Saving…",async()=>{
    await request("save",config);
    if(results.length)reset();
    return "Saved to this project.";
  });
};
$("add").onclick=()=>{
  if(config.agents.length>=crewLimit)return;
  config.agents.push(newMember());
  edit();reset();$("editor").lastChild.querySelector("input").focus();
};
window.onhashchange=()=>{if(!busy) $("notice").textContent="";route();window.scrollTo(0,0)};
action("Loading project…",async()=>{
  await new Promise(resolve=>window.addEventListener("DOMContentLoaded",resolve,{once:true}));
  state=await request("state");config=state.config;
  $("project").textContent="●  "+state.project;
  edit();info();route();if($("limits").hidden)readLimits();
  if(state.active)watchJob(state.active);
  return state.warning;
});
