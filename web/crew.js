"use strict";
const crewLimit=16;
const finishes={amber:"#ffca69",ice:"#8bdcff",rose:"#ff8499",mint:"#70efb8",violet:"#c8a9ff"};
let arranging=false,dragIndex=null;
function addSlot(){
  const slot=node("button","","vacancy");
  slot.append(node("span","＋"),node("b","Add to crew"),
    node("small","SLOT "+String(config.agents.length+1).padStart(2,"0")));
  slot.disabled=busy;
  slot.onclick=()=>customize();
  $("roster").append(slot);
}
function newMember(){
  let n=1;
  while(config.agents.some(a=>a.name.toLowerCase()==="agent"+n)) n++;
  const robot=units.map((_,i)=>i+1).find(id=>!config.agents.some(a=>unit(a)===id)) ||
    config.agents.length%units.length+1;
  return {name:"Agent"+n,profile:"local-map",task:"*",robot};
}
function crewControls(){
  const n=config.agents.length;
  $("capacity").textContent=n+" / "+crewLimit;
  $("arranging").hidden=!arranging;
  $("arrange").setAttribute("aria-pressed",arranging);
  $("arrange").textContent=arranging?"Done":"Arrange";
  $("arrange").disabled=busy||!!results.length;
  $("recruit").disabled=busy||!!results.length||n>=crewLimit;
  $("layout").setAttribute("aria-pressed",!!config.compact);
  $("roster").classList.toggle("compact",!!config.compact);
  $("roster").classList.toggle("sorting",arranging);
}
$("layout").onclick=()=>{config.compact=!config.compact;crewControls()};
$("arrange").onclick=()=>{arranging=!arranging;roster()};
$("crewSave").onclick=()=>$("save").click();
$("recruit").onclick=()=>customize();
function updateCrew(agent,message){
  current=Math.max(0,config.agents.indexOf(agent));
  edit();roster();
  $("announce").textContent=message;
  $("roster").children[current]?.querySelector(".personalize,.portrait")?.focus();
}
function moveMember(from,to){
  const agents=config.agents;
  if(!arranging||busy||results.length||from===to||from<0||to<0||to>=agents.length)return;
  const control=document.activeElement.classList.contains("earlier")?".earlier":".later";
  const [agent]=agents.splice(from,1);
  agents.splice(to,0,agent);
  updateCrew(agent,agent.name+" moved to position "+(to+1)+" of "+agents.length);
  $("roster").children[to].querySelector(control+":enabled")?.focus();
}
function styleMember(row,a,i){
  if(Object.hasOwn(finishes,a.finish)){
    for(const el of [row,row.querySelector(".portrait")])el.style.setProperty("--color",finishes[a.finish]);
  }
  if(!arranging)return;
  const rail=row.querySelector(".rail");
  const grip=node("span","⠿","grip");
  grip.draggable=true;grip.title="Drag to reorder";
  grip.setAttribute("aria-hidden","true");
  const earlier=node("button","←"),later=node("button","→");
  const customizeButton=node("button","Customize","personalize");
  customizeButton.setAttribute("aria-label","Customize "+a.name);
  customizeButton.onclick=()=>customize(a);
  earlier.setAttribute("aria-label","Move "+a.name+" earlier");
  later.setAttribute("aria-label","Move "+a.name+" later");
  earlier.className="earlier";later.className="later";
  earlier.disabled=i===0||busy;
  later.disabled=i===config.agents.length-1||busy;
  customizeButton.disabled=busy;
  earlier.onclick=()=>moveMember(i,i-1);
  later.onclick=()=>moveMember(i,i+1);
  rail.replaceChildren(grip,earlier,customizeButton,later);
  function clear(){
    dragIndex=null;
    for(const el of $("roster").children)el.classList.remove("dragging","before","after");
  }
  grip.ondragstart=e=>{
    if(busy){e.preventDefault();return}
    dragIndex=i;
    e.dataTransfer.effectAllowed="move";
    e.dataTransfer.setData("text/plain",String(i));
    e.dataTransfer.setDragImage(row,30,30);
    row.classList.add("dragging");
  };
  grip.ondragend=clear;
  row.ondragover=e=>{
    if(dragIndex===null||dragIndex===i)return;
    e.preventDefault();
    row.classList.add(dragIndex<i?"after":"before");
  };
  row.ondragleave=e=>{
    if(!row.contains(e.relatedTarget))row.classList.remove("before","after");
  };
  row.ondrop=e=>{
    if(dragIndex===null)return;
    e.preventDefault();
    const from=dragIndex;
    clear();moveMember(from,i);
  };
}
function customize(original){
  if(busy||results.length||(!original&&config.agents.length>=crewLimit))return;
  const draft=original?{...original}:newMember();
  $("crewTitle").textContent=original?"Customize robot":"Add to crew";
  $("acceptMember").textContent=original?"Apply changes":"Add to crew";
  $("callSign").value=draft.name;
  $("mission").value=draft.task;
  $("mission").placeholder="What should this robot do?";
  $("memberError").textContent="";
  $("retire").hidden=!original||config.agents.length===1;
  $("finish").value=Object.hasOwn(finishes,draft.finish)?draft.finish:"";
  const tool=$("memberProfile");
  tool.replaceChildren(...[...new Set([...state.profiles,draft.profile])].map(p=>new Option(p,p)));
  tool.value=draft.profile;
  tool.onchange=()=>$("memberNote").textContent=state.tools[tool.value]||"Profile unavailable";
  tool.onchange();
  function paint(){
    const display=$("modelArt");
    display.className="unit"+draft.robot;
    display.style.setProperty("--color",finishes[$("finish").value]||"");
    display.textContent=units[draft.robot-1];
    Array.from($("models").children).forEach((el,i)=>el.setAttribute("aria-pressed",i+1===draft.robot));
  }
  $("models").replaceChildren(...units.map((name,i)=>{
    const choice=node("button","","unit"+(i+1));
    choice.type="button";choice.title=name;choice.setAttribute("aria-label",name);
    choice.onclick=()=>{draft.robot=i+1;paint()};
    return choice;
  }));
  $("finish").onchange=paint;
  paint();
  $("cancelMember").onclick=()=>$("custom").close();
  $("retire").onclick=()=>{
    if(!original||config.agents.length<=1||!confirm("Remove "+original.name+" from this crew?"))return;
    config.agents.splice(config.agents.indexOf(original),1);
    parked.delete(original);
    $("custom").close();
    updateCrew(config.agents[0],original.name+" removed");
  };
  $("member").oninput=()=>{$("memberError").textContent=""};
  $("member").onsubmit=e=>{
    e.preventDefault();
    draft.name=$("callSign").value.trim();
    draft.task=$("mission").value;
    draft.profile=tool.value;
    draft.finish=$("finish").value;
    const error=$("memberError");
    if(!/^[A-Za-z0-9_-]{1,48}$/.test(draft.name)){
      error.textContent="Use letters A–Z, digits, hyphens or underscores for the call sign.";return;
    }
    if(config.agents.some(a=>a!==original&&a.name.toLowerCase()===draft.name.toLowerCase())){
      error.textContent="That call sign is already in use.";return;
    }
    if(!draft.task.trim()){error.textContent="Write a short mission.";return}
    if(original)Object.assign(original,draft);
    else config.agents.push(draft);
    $("custom").close();
    arranging=true;
    updateCrew(original||draft,draft.name+(original?" updated":" added to crew"));
  };
  $("custom").showModal();
  $("callSign").select();
}
