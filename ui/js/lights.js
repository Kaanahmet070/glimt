// the lights page: what is connected, its settings, and adding more
const ADD={ strip:[L("Govee strip"),L("RGBIC strips with LAN Control, over your own network"),L("Turn on LAN Control for the strip in the Govee Home app first.")],
  keyboard:[L("Razer keyboard"),L("Through Razer Synapse, without touching its settings"),L("Razer Synapse must be running.")],
  desk:[L("iStrip+ LED strip"),L("Bluetooth strips used with the iStrip+ phone app"),""],
  laptop:[L("Clevo laptop keyboard"),L("Laptops that come with the Clevo Control Center, such as Monster"),L("Control Center must be installed.")] };
const tell=(box,text,bad)=>{ box.textContent=text; box.classList.toggle("bad",!!bad); };
const sayLine=()=>Object.assign(document.createElement("p"),{className:"say"});
const PAGES={ guide:"https://github.com/Kaanahmet070/glimt/blob/main/docs/ADD-A-LIGHT.md", releases:"https://github.com/Kaanahmet070/glimt/releases/latest" };
const openPage=which=>app?host({type:"open",text:which}):window.open(PAGES[which]);

async function renderLights(v){
  const K=await api("/api/lights"); if(sel!=="__lights") return; v.innerHTML="";
  cfg.lights??=[];
  header(v,L("Lights"),L("Claude's signals show on every light that is switched on here."));
  for(const k of Object.keys(ADD)) if(added(k)) v.appendChild(builtInCard(k));
  cfg.lights.forEach((x,i)=>v.appendChild(lightCard(x,i,K.kinds.find(k=>k.key===x.kind))));

  const c=document.createElement("div"); c.className="card"; c.innerHTML=`<h2>${L("Add a light")}</h2>`;
  const g=document.createElement("div"); g.className="fx kinds"; c.appendChild(g);
  const tile=(name,about,fn)=>{ const b=document.createElement("button"); b.className="tile"; b.innerHTML="<div></div><div class='sub'></div>"; b.firstChild.textContent=name; b.lastChild.textContent=about; b.onclick=fn; g.appendChild(b); };
  for(const k of Object.keys(ADD)) if(!added(k)) tile(ADD[k][0],ADD[k][1],()=>addBuiltIn(k));
  for(const k of K.kinds) tile(k.name,k.about,()=>addLight(k));
  v.appendChild(c);

  const o=document.createElement("div"); o.className="card";
  o.innerHTML=`<h2>${L("Your light is not listed?")}</h2><div class="meaning">${L("A light of any kind can be added with one small Python file. Put it in the add-ons folder and it appears above. Only use files you trust: they run on your computer.")}</div>`;
  for(const [f,why] of Object.entries(K.broken)){ const p=sayLine(); tell(p,L("{f} could not be loaded: {why}",{f,why}),true); p.style.marginBottom="12px"; o.appendChild(p); }
  const r=document.createElement("div"); r.className="row";
  r.append(btn(L("Open the add-ons folder"),()=>api("/api/lights/folder",{})),btn(L("How to write one"),()=>openPage("guide"))); o.appendChild(r); v.appendChild(o);
  pollStatus();
}
const reveal=card=>card?.scrollIntoView({block:"center",behavior:still?"auto":"smooth"});
async function addBuiltIn(k){
  cfg[k]??={}; cfg[k].added=true; cfg[k].enabled=k!=="desk";   // the desk strip needs its address first
  await api("/api/config",cfg); if(k==="laptop"){ kb=await api("/api/laptop"); renderNav(); }
  await renderLights($("#view")); const card=$(`[data-light="${k}"]`); reveal(card);
  if(k!=="desk") card?.querySelector(".test")?.click();
}
async function addLight(kind){
  const x={kind:kind.key,name:kind.name,enabled:true,brightness:1,settings:{}};
  for(const f of kind.fields) if(f.default!==undefined) x.settings[f.key]=f.default;
  cfg.lights.push(x); await saveLights(); await renderLights($("#view"));
  const card=$(`[data-light="x${cfg.lights.length-1}"]`); reveal(card); card?.querySelectorAll(".fields input")[1]?.focus({preventScroll:true});
}
function shell(key,name,on,change,help){
  const c=document.createElement("div"); c.className="card"; c.dataset.light=key; c.appendChild(lightRow(name,help||"",on,change)); return c;
}
function testButton(body,say){
  const b=btn(L("Test"),async()=>{ b.disabled=true; tell(say,L("Trying…")); let r; try{ r=await api("/api/lights/test",body()); }catch(e){ r={error:String(e)}; } b.disabled=false;
    tell(say,r.ok?L("It works."):L("Could not reach it: {why}",{why:r.error}),!r.ok); },"test"); return b;
}
function builtInCard(k){
  const c=shell(k,ADD[k][0],!!cfg[k].enabled,on=>setBuiltIn(k,on),ADD[k][2]), say=sayLine(), g=document.createElement("div"); g.className="grid";
  const act=document.createElement("div"); act.className="actions";
  if(k==="strip"){ const s=cfg.strip;
    g.append(slider(s,"points",L("Points on the strip"),6,40,1,L("How many points the effect is drawn with; the strip blends between them")),
      slider(s,"fps",L("Frames per second"),8,30,1,L("Higher = smoother")), slider(s,"gamma",L("Colour curve"),1,3,0.05,L("Higher = darker dark parts"))); }
  if(k==="keyboard") g.append(slider(cfg.keyboard,"fps",L("Frames per second"),10,40,1,L("Higher = smoother")));
  if(k==="desk") deskSettings(c,g,act); else act.append(testButton(()=>({kind:k}),say));
  if(k==="laptop"&&cfg.laptop.enabled) act.append(btn(L("Keyboard effects"),()=>go("__laptop")));
  act.append(btn(L("Remove"),async()=>{ cfg[k].added=false; await setBuiltIn(k,false); await api("/api/config",cfg); renderNav(); renderView(); }));
  if(g.children.length) c.appendChild(g); c.append(act,say); return c;
}
function deskSettings(x,gm,act){
  const m=cfg.desk, sub=x.querySelector(".sub");
  if(m.address){ sub.id="deskState"; sub.textContent=L("Reading its state…"); } else sub.textContent=L("Enter the strip's Bluetooth address, save, then switch it on. A Bluetooth scanner app on your phone shows the address.");
  const r=document.createElement("div"); r.className="row";
  const ai=Object.assign(document.createElement("input"),{type:"text",value:m.address||"",placeholder:"AA:BB:CC:DD:EE:FF",spellcheck:false});
  ai.setAttribute("aria-label",L("Bluetooth address"));
  ai.oninput=()=>{ m.address=ai.value.replace(/[^0-9a-f]/gi,"").toUpperCase().slice(0,12); markDirty(); };
  const rc=document.createElement("input"); rc.type="color"; rc.value=hex(m.rest_color); rc.oninput=()=>{ m.rest_color=unhex(rc.value); markDirty(); };
  const day=btn(L("Daylight"),()=>{ m.rest_color=[255,214,170]; rc.value=hex(m.rest_color); markDirty(); });
  r.append(L("Bluetooth address"),ai,toggle(m,"rest_on",L("Stay on after a signal")),L("Normal colour"),rc,day); x.appendChild(r);
  gm.style.marginTop="14px";
  gm.append(slider(m,"brightness",L("Signal brightness"),0.1,1,0.05,""), slider(m,"rest_brightness",L("Normal brightness"),0.05,1,0.05,L("After a signal")),
    slider(m,"hold_minutes",L("Stay connected (min)"),0,60,1,L("After the last signal; iStrip+ cannot connect during this time")),
    slider(m,"late_release_minutes",L("Let go while waiting long (min)"),0,180,5,L("This long after the red wave it returns to normal; the other lights keep reminding you")));
  if(m.breath) gm.append(slider(m.breath,"wait",L("Breath: waiting (s)"),1,10,0.1,L("Higher = calmer breathing")), slider(m.breath,"wait_urgent",L("Breath: urgent (s)"),0.8,6,0.1,""),
    slider(m.breath,"wait_late",L("Breath: late (s)"),1,12,0.1,""), slider(m,"breath_min",L("Dimmest point of a breath"),0,0.7,0.01,L("0 = goes out completely")));
  act.append(btn(L("Release to phone"),()=>api("/api/desk_release",{}).then(()=>{ toast(L("The LED is free for your phone for 3 minutes")); pollStatus(); })));
}
function lightCard(x,i,kind){
  const c=shell("x"+i,x.name,x.enabled!==false,on=>{ x.enabled=on; return saveLights(); },kind?kind.help||kind.about:L("The add-on for this light is missing: {kind}",{kind:x.kind}));
  const say=sayLine(), act=document.createElement("div"); act.className="actions"; let timer;
  const keep=()=>{ clearTimeout(timer); timer=setTimeout(saveLights,400); };
  const f=document.createElement("div"); f.className="fields";
  const line=(label,value,put,o={})=>{
    const l=document.createElement("label"), n=document.createElement("input"); n.type=o.type==="number"?"number":"text"; n.value=value??""; n.placeholder=o.example||""; n.spellcheck=false;
    n.oninput=()=>{ put(n.type==="number"?Number(n.value):n.value.trim()); keep(); }; l.append(label,n);
    if(o.hint) l.append(Object.assign(document.createElement("span"),{className:"sub",textContent:o.hint})); f.appendChild(l); };
  line(L("Name"),x.name,t=>{ x.name=t||x.kind; c.querySelector(".dev span").textContent=x.name; });
  x.settings??={}; for(const q of kind?.fields||[]) line(q.label,x.settings[q.key],t=>{ x.settings[q.key]=t; },q);
  c.appendChild(f);
  if(kind&&!kind.events){ const was=dirty, g=document.createElement("div"); g.className="grid"; g.appendChild(slider(x,"brightness",L("Brightness"),0.1,1,0.05,"",()=>{ if(!was) setDirty(false); keep(); })); c.appendChild(g); }
  if(kind) act.append(testButton(()=>x,say));
  act.append(btn(L("Remove"),async()=>{ clearTimeout(timer); cfg.lights.splice(i,1); await saveLights(); renderView(); })); c.append(act,say); return c;
}
