"use strict";

const alertOptions=["enabled","errors","runs","tasks","limits"];
const quotaLabels={ok:"Available",low:"Running low",exhausted:"Exhausted",unknown:"No data",stale:"Out of date",error:"Source error"};
let settingsDirty=false, limitRead=0, notificationsReady=false, inboxSequence;

function quotaText(warnings){
  return warnings.map(w=>w.profile+" · "+quotaLabels[w.status]+(w.available_at?" · resets "+dateLabel(w.available_at):"")).join(" / ");
}
function quotaPreview(warnings){
  $("quotaWarning").hidden=!warnings.length;
  $("quotaWarning").textContent=quotaText(warnings);
}
function displayLimits(data){
  const {limits,alerts,settings,windows,delivery}=data;
  if(inboxSequence!==undefined&&inboxSequence!==data.queue_version)refreshTasks();
  inboxSequence=data.queue_version;
  $("measure").hidden=!data.can_measure;
  $("measure").disabled=data.reader_status==="Updating";
  $("measureStatus").textContent=data.reader_status;
  const plans=$("plans");
  const critical=limits.providers.filter(p=>p.status==="exhausted").length;
  const low=limits.providers.filter(p=>p.status==="low").length;
  const ok=limits.providers.filter(p=>p.status==="ok").length;
  $("limitBadge").textContent=critical+low||"";
  $("limitSummary").textContent=limits.status==="fresh"?
    ok+" available · "+low+" low · "+critical+" exhausted":"Provider quotas";
  $("limitStamp").textContent={
    fresh:"Measured "+dateLabel(limits.checked_at)+" · Local export checked every 30 seconds.",
    stale:"Last measurement "+dateLabel(limits.checked_at)+". Refresh the source before planning work.",
    unavailable:"Cannot read a valid quota export. Check the source file and its timestamps.",
    unconfigured:"Start the server with --limits followed by the path to a Token Limits status.json file. The dashboard reads this file locally."
  }[limits.status];
  $("limitStamp").className=limits.status;
  plans.replaceChildren();
  for(const plan of limits.providers){
    const row=node("article","","quotaPlan "+plan.status);
    const head=node("div","","itemHead");
    head.append(node("b",plan.name));
    if(plan.alias)head.append(node("small",plan.alias));
    head.append(node("span",quotaLabels[plan.status],"tag"));
    row.append(head);
    for(const w of plan.windows){
      const line=node("div","","windowLine");
      line.append(node("span",w.name+(w.blocking?"":" · extra")));
      const meter=node("meter","");
      meter.min=0;meter.max=100;meter.value=w.used_pct??0;
      meter.setAttribute("aria-label",plan.name+" "+w.name+" used");
      const unavailable=w.used_pct===null||plan.status==="error";
      line.append(unavailable?node("span","—"):meter,node("b",unavailable?"N/A":w.used_pct+"% used"));
      line.append(node("small",w.resets_at&&w.resets_at>Date.now()/1000?"Resets "+dateLabel(w.resets_at):"Reset unknown"));
      row.append(line);
    }
    if(!plan.windows.length)row.append(node("small","No reported quota window."));
    if(plan.available_at)row.append(node("small","Available after "+dateLabel(plan.available_at),"reopens"));
    plans.append(row);
  }
  if(!settingsDirty){
    for(const id of alertOptions)$("alert-"+id).checked=settings[id];
    $("alert-threshold").value=settings.threshold;
  }
  $("alert-enabled").disabled=$("testAlert").disabled=!windows;
  $("delivery").textContent=windows?"Windows · "+delivery:"Desktop notifications require Windows. Session alerts stay here.";
  $("alertLog").replaceChildren(...alerts.map(a=>{
    const link=node("a","","event "+a.category);
    link.href="#"+a.page;
    link.append(node("small",dateLabel(a.at)),node("b",a.title),node("span",a.body));
    return link;
  }));
  if(!alerts.length)$("alertLog").textContent="No alerts this session.";
  notificationsReady=true;
}
async function readLimits(){
  const seq=++limitRead;
  try{
    const data=await request("notifications",{});
    if(seq===limitRead)displayLimits(data);
  }catch(e){if(!$("limits").hidden)$("limitStamp").textContent=e.message}
}
$("alertSettings").oninput=()=>{settingsDirty=true};
$("alertSettings").onsubmit=async e=>{
  e.preventDefault();
  if(!notificationsReady)return;
  const settings={threshold:Number($("alert-threshold").value)};
  for(const id of alertOptions)settings[id]=$("alert-"+id).checked;
  try{
    const data=await request("preferences",settings);
    settingsDirty=false;limitRead++;displayLimits(data);
    $("delivery").textContent="Saved. "+$("delivery").textContent;
  }catch(e){$("delivery").textContent=e.message}
};
$("refreshLimits").onclick=readLimits;
$("measure").onclick=async()=>{
  if(!confirm("Run the configured quota reader? It can contact providers and update the local export."))return;
  $("measure").disabled=true;
  try{
    let data=await request("measure",{});
    displayLimits(data);
    for(let i=0;i<45&&data.reader_status==="Updating";i++){
      await pause(1000);
      if(!$("limits"))return;
      data=await request("notifications",{});
    }
    displayLimits(data);
  }catch(e){$("measureStatus").textContent=e.message}
  finally{if($("measure"))$("measure").disabled=false}
};
$("testAlert").onclick=async()=>{
  $("testAlert").disabled=true;
  try{
    let data=await request("test-alert",{});
    for(let i=0;i<15&&data.delivery==="Sending…";i++){
      await pause(850);data=await request("notifications",{});
    }
    displayLimits(data);
  }catch(e){$("delivery").textContent=e.message}
  finally{$("testAlert").disabled=false}
};
setInterval(()=>{if($("limits")&&!document.hidden)readLimits()},30000);
