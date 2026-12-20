// the room page, and the parts other pages share
const EV={ done:L("Finished"), ack:L("Message received"), error:L("Stopped by an error"), wait:L("Your answer was needed") };
const LOCALE=LANG==="tr"?"tr-TR":"en-GB";
function sayNow(){
  const a=$("#now"); if(!a) return;
  const m=Math.floor(sig.seconds/60), h=Math.floor(m/60);
  a.textContent=sig.text||L("All quiet");
  $("#nowSub").textContent=sig.signal.startsWith("wait") ? (m<1?L("Asked just now."):h?L("Waiting for {h} h {m} min.",{h,m:m%60}):L("Waiting for {m} min.",{m}))
    : sig.signal ? L("The lights will be back to normal in a moment.") : L("When Claude has news, the lights glow here and in your room together.");
  $("#stopBtn").hidden=!sig.signal;
}
// every light in one list: the ones built in and the ones added
const BUILT_IN={ strip:[L("Ceiling strip (Govee)"),L("Returns to its previous state after a signal")], keyboard:[L("Razer keyboard"),L("Returns to its own lighting after a signal")],
  desk:[L("Desk LED"),""], laptop:[L("Laptop keyboard"),L("Returns to its main colour after a signal")] };
async function saveLights(){ const r=await api("/api/lights",{lights:cfg.lights}); if(!r.ok) toast(L("Could not save")); return r.ok; }
function lightRow(name,sub,on,change,id=""){
  const r=document.createElement("label"); r.className="dev";
  r.innerHTML=`<div><span></span><div class="sub"></div></div><input type="checkbox" class="switch">`;
  r.querySelector("span").textContent=name; const s=r.querySelector(".sub"); s.textContent=sub; if(id) s.id=id;
  const i=r.querySelector("input"); i.checked=on; i.setAttribute("aria-label",name);
  i.onchange=async()=>{ const ok=await change(i.checked); toast(!ok?L("Could not save"):i.checked?L("{name}: signals on",{name}):L("{name}: signals off",{name})); };
  return r;
}
async function setBuiltIn(key,on){
  cfg[key]??={}; cfg[key].enabled=on; const q=await api("/api/device",{name:key,on}); if(key==="laptop"){ api("/api/laptop",{}); renderNav(); } return q.ok;
}
function builtInRow(key){
  const A=cfg.laptop?.ambient, fx=key==="laptop" && A?.on && kb?.effects?.find(f=>f.key===A.effect);
  const sub=key==="desk"?(cfg.desk.address?L("Reading its state…"):L("Enter its Bluetooth address under Lights")):fx?L("Own effect: {name}",{name:fx.name}):BUILT_IN[key][1];
  return lightRow(BUILT_IN[key][0],sub,cfg[key].enabled,on=>setBuiltIn(key,on),key==="desk"&&cfg.desk.address?"deskState":"");
}
const added=k=>cfg[k]&&(cfg[k].enabled||cfg[k].added);
function renderHome(v){
  const stop=btn(L("Stop the lights"),()=>api("/api/send",{action:"stop"}).then(()=>{ toast(L("Stopped")); pollStatus(); })); stop.id="stopBtn";
  const h=header(v,"","",stop); h.querySelector("h1").id="now"; h.querySelector("p").id="nowSub"; sayNow();
  const start=document.createElement("div"); v.appendChild(start); firstSteps(start);
  roomView(v,L("The lights in your room right now"));
  const two=document.createElement("div"); two.className="two";
  const d=document.createElement("div"); d.className="card"; d.innerHTML=`<h2>${L("Lights")}</h2>`;
  const mine=Object.keys(BUILT_IN).filter(added);
  mine.forEach(k=>d.appendChild(builtInRow(k)));
  (cfg.lights||[]).forEach(x=>d.appendChild(lightRow(x.name,"",x.enabled!==false,on=>{ x.enabled=on; return saveLights(); })));
  if(!mine.length && !cfg.lights?.length) d.insertAdjacentHTML("beforeend",`<p class="meaning">${L("No lights yet. Add the first one and Claude's signals will show on it.")}</p>`);
  const more=btn(L("Add a light"),()=>go("__lights")); more.style.marginTop="12px"; d.appendChild(more);
  const e=document.createElement("div"); e.className="card"; e.innerHTML=`<h2>${L("Recent events")}</h2><div id="events"></div>`;
  two.append(d,e); v.appendChild(two); pollStatus();
}
async function firstSteps(box){ // only until Claude Code is connected
  const c=await api("/api/claude"); if(c.state==="connected") return;
  const d=document.createElement("div"); d.className="card notice"; box.appendChild(d); claudeCard(d,c.state,()=>{ box.innerHTML=""; });
}
function claudeCard(box,state,done){
  const say={ off:L("Glimt adds a few lines to Claude Code's settings so it hears when Claude starts, finishes or needs you. Your other settings stay as they are."),
    elsewhere:L("Claude Code is connected to another copy of Glimt. Connect this one instead?"),
    unreadable:L("Claude Code's settings file could not be read, so Glimt did not change it. Check ~/.claude/settings.json for a typing mistake."),
    connected:L("Connected. Signals work even when Glimt is closed.") };
  box.innerHTML=`<h2>${state==="connected"?"Claude Code":L("Connect Claude Code")}</h2><div class="meaning">${say[state]}</div>`;
  if(state==="unreadable") return;
  const on=state!=="connected";
  box.appendChild(btn(on?L("Connect"):L("Disconnect"),async()=>{ const r=await api("/api/claude",{on});
    if(r.error) return claudeCard(box,"unreadable",done);
    toast(on?L("Connected. New Claude Code sessions will use your lights."):L("Disconnected")); if(done) done(); else claudeCard(box,r.state); },on?"primary":""));
}
function showEvents(list){
  const el=$("#events"), key=list.map(e=>e.at+e.action).join(); if(!el || el.dataset.key===key) return;
  el.dataset.key=key; const today=new Date().toDateString();
  el.innerHTML=list.map(e=>{ const d=new Date(e.at*1000), clock=d.toLocaleTimeString(LOCALE,{hour:"2-digit",minute:"2-digit"});
    return `<div class="ev"><i style="border-color:${hex(cfg.effects[e.action]?.color||[165,163,191])}"></i><span>${EV[e.action]}</span><time>${d.toDateString()===today?clock:d.toLocaleDateString(LOCALE,{day:"numeric",month:"short"})+" "+clock}</time></div>`; }).join("")
    || `<div class="sub">${L("Nothing yet. Send a message in Claude Code and it shows up here.")}</div>`;
}

function slider(obj,key,label,min,max,step,hint,onchange){
  const w=document.createElement("div"); w.className="field";
  const val = obj[key] ?? min;
  w.innerHTML=`<label>${label}<span>${val}</span></label><input type="range" aria-label="${label}" min="${min}" max="${max}" step="${step}" value="${val}">${hint?`<div class="hint">${hint}</div>`:""}`;
  const inp=w.querySelector("input"), out=w.querySelector("span");
  inp.oninput=()=>{ obj[key]=step>=1?parseInt(inp.value):parseFloat(inp.value); out.textContent=obj[key]; markDirty(); onchange&&onchange(); };
  return w;
}
function toggle(obj,key,label){
  const l=document.createElement("label"); l.className="toggle";
  l.innerHTML=`<input type="checkbox" ${obj[key]!==false?"checked":""}> ${label}`;
  l.querySelector("input").onchange=ev=>{ obj[key]=ev.target.checked; markDirty(); };
  return l;
}

function renderView(){
  const v=$("#view"); v.innerHTML="";
  if(sel==="__home") return renderHome(v);
  if(sel==="__lights") return renderLights(v);
  if(sel==="__settings") return renderSettings(v);
  if(sel==="__laptop") return renderLaptop(v);
  const f=EFFECTS.find(x=>x.key===sel), e=cfg.effects[sel];
  const play=async()=>{ setLive(false); await save(true); await api("/api/preview",{effect:sel,seconds:e.duration||8}); toast(L("Playing on the lights")); };
  header(v,f.name,f.sub+".",btn(L("Replay"),()=>{ t0=performance.now(); }),btn(L("Try on the lights"),play,"primary"));
  roomView(v,`${L("Preview")}: ${f.name}`);
  renderTune(v);

  const c2=document.createElement("div"); c2.className="card"; c2.innerHTML=`<h2>${L("Movement")}</h2>`;
  const top=document.createElement("div"); top.className="row";
  if(e.enabled!==undefined) top.append(toggle(e,"enabled",L("Use this effect")));
  if(e.kind==="ring"){ const l=toggle(e,"inward",L("Inwards (from the edges to the centre)")); if(e.inward===undefined){e.inward=false; l.querySelector("input").checked=false;} top.append(l); }
  c2.appendChild(top);
  const grid=document.createElement("div"); grid.className="grid"; grid.style.marginTop="14px";
  for(const [k,label,mn,mx,st,hint] of PARAMS[e.kind]) grid.appendChild(slider(e,k,label,mn,mx,st,hint,()=>{ if(k==="duration") t0=performance.now(); }));
  c2.appendChild(grid);
  v.appendChild(c2);
}
