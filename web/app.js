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
  const id = ["deploy","configure","tasks","resources"].includes(location.hash.slice(1))
    ? location.hash.slice(1) : "deploy";
  if (state && id==="resources") info(); document.querySelectorAll("section").forEach(s => s.hidden = s.id !== id);
  document.querySelectorAll("nav a").forEach(a => {
    if (a.hash === "#"+id) a.setAttribute("aria-current","page");
    else a.removeAttribute("aria-current");
  });
}
const units=["Circuit","Forge","Violet","Titan","Pulse","Atlas","Onyx","Nova"];
function unit(a) {
  return Number.isInteger(a.robot) && a.robot>=1 && a.robot<=8 ?
    a.robot : config.agents.indexOf(a)+1;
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
function roster() {
  $("run").textContent = subset ? "Run selected →" : "Run fleet →";
  const agents = subset || config.agents;
  $("summary").textContent = agents.length+(agents.length===1?" agent   /   ":" agents   /   ")+config.parallel+" parallel   /   "+config.timeout+"s timeout";
  $("roster").replaceChildren();
  agents.forEach((a,i) => {
    const row = node("div","","row"), label = node("div",""), r = results[i];
    label.append(node("b",a.name),node("small",a.profile));
    const status = r?.status || "draft";
    row.classList.add("unit"+unit(a));
    const top=node("div","","top");
    top.append(node("span","UNIT "+String(config.agents.indexOf(a)+1).padStart(2,"0"),"num"),
      node("span",status,"status "+status));
    row.append(top,portrait(a,!r?"idle":ticket?"readyPose":"activePose"),label,
      node("span",a.task,"task"));
    decorate(row,a,attempts[i]);
    if (r) row.append(node("pre",r.command+"\n"+r.detail));
    $("roster").append(row);
  });
  $("hint").textContent = ticket ? "Only ready agents will run. Check each command." :
    agents.every(a=>a.profile==="demo") ? "Offline demo · Counts project entries without AI calls." :
    "Profiles run with your permissions and may incur costs.";
  if (results.some(r=>r.status==="timeout")) $("hint").textContent="Check for running child tools before retrying.";
  $("retry").hidden = !!ticket || !results.some(r => r.status !== "ok");
  $("preview").textContent = subset ? "Preview full fleet" : "Preview";
  const total=agents.reduce((n,a)=>n+(a.runs??1),0);
  if(total>agents.length) $("hint").textContent="Up to "+total+" runs. Keep this tab open. Profiles may incur costs.";
  $("run").disabled = busy || !ticket || !results.some(r=>r.status==="ready");
}
function reset() {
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
  $("add").disabled=config.agents.length>=8;
  for (const key of ["parallel","timeout"]) {
    $(key).value=config[key];
    $(key).oninput=()=>{config[key]=Number($(key).value);reset()};
  }
}
function info() {
  $("metrics").replaceChildren(node("div","Concurrent slots per batch   /   "+Math.min(config.parallel,config.agents.length),"metric"),...Object.entries(state.counts).map(([k,v])=>node("div",k.toUpperCase()+"    /    "+v,"metric")));
  $("profiles").textContent=state.profiles.join("   ·   ");
  $("queue").replaceChildren(...(state.tasks||[]).map(t=>node("div",
    "#"+t.id+"   /   "+t.name+"   /   "+t.status+"\n"+t.task+"\n"+t.result,"metric")));
  if (!state.tasks) $("queue").textContent="Queue unavailable. Check the project database and refresh.";
  else if (!state.tasks.length) $("queue").textContent="No tasks in this project.";
}
async function action(message, fn) {
  if (busy) return;
  const origin=document.activeElement; busy=true;
  $("notice").textContent=message; if(config) $("notice").scrollIntoView({block:"nearest"});
  const controls=config?[...document.querySelectorAll("button,input,textarea,select")].filter(e=>!e.disabled):[];
  controls.forEach(e=>e.disabled=true);
  try { $("notice").textContent=await fn() || ""; }
  catch(e) {ticket=null; $("notice").textContent=e.message;}
  finally {
    busy=false;controls.forEach(e=>e.disabled=false);
    if(config){roster();scheduleHint();$("add").disabled=config.agents.length>=8;}
    const notice=$("notice");
    if (notice.textContent && !["BODY","A"].includes(origin.tagName)) {
      notice.tabIndex=-1;
      notice.focus({preventScroll:true});
      notice.scrollIntoView({block:"start"});
    } else if(origin.tagName==="BUTTON") origin.focus();
  }
}
function preview(agents) {
  action("Checking commands…",async()=>{
    reset();subset=agents;
    const plan=await request("preview",{...config,agents:agents||config.agents});
    results=plan.results;ticket=plan.ticket;
    return "Preview only. No processes started.";
  });
}
$("preview").onclick=()=>preview(null);
$("retry").onclick=()=>preview((subset||config.agents).filter((a,i)=>results[i].status!=="ok"));
$("run").onclick=()=>action("Running fleet…",async()=>{
  return runBatch();
});
$("save").onclick=()=>{
  if(confirm("Save this fleet and replace any existing project draft?")) action("Saving…",async()=>{
    reset();await request("save",config);return "Saved in .agent-bus/fleet.json";
  });
};
$("add").onclick=()=>{
  let n=1;
  while(config.agents.some(a=>a.name.toLowerCase()==="agent"+n)) n++;
  const robot=units.map((_,i)=>i+1).find(id=>!config.agents.some(a=>unit(a)===id));
  config.agents.push({name:"Agent"+n,profile:"demo",task:"",robot});
  edit();reset();$("editor").lastChild.querySelector("input").focus();
};
$("refresh").onclick=()=>action("Refreshing…",async()=>{state=await request("state");info()});
window.onhashchange=()=>{if(!busy) $("notice").textContent="";route();window.scrollTo(0,0)};
action("Loading project…",async()=>{
  await new Promise(resolve=>window.addEventListener("DOMContentLoaded",resolve,{once:true}));
  state=await request("state");config=state.config;
  $("project").textContent="●  "+state.project;
  edit();info();route();return state.warning;
});
