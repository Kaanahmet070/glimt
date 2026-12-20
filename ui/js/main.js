// saving, status and start-up
async function save(quiet){
  await api("/api/config", cfg);
  setDirty(false);
  if(!quiet) toast(L("Saved"));
}

async function pollStatus(){
  try{
    const s = await fetch("/api/status").then(r=>r.json());
    heard(s); sayNow(); showEvents(s.events);
    const ds=$("#deskState"); if(ds) ds.textContent = DESK_STATES[s.desk] || s.desk;
  }catch(_){}
}

$("#bar span").textContent=L("You have unsaved changes"); $("#undoBtn").textContent=L("Undo"); $("#saveBtn").textContent=L("Save");
$("#saveBtn").onclick=()=>save();
$("#undoBtn").onclick=()=>{ setLive(false); reload().then(()=>{ setDirty(false); toast(L("Changes undone")); }); };
async function reload(){ // settings may have changed outside this page: tray menu, another window, Control Center
  cfg=await api("/api/config"); if(cfg.laptop) kb=await api("/api/laptop"); renderNav(); renderView();
}
// inside Glimt.exe
let app=null;
window.chrome?.webview?.addEventListener("message",e=>{
  const m=e.data; app={tray:m.tray,startup:m.startup};
  document.querySelectorAll("[data-host]").forEach(i=>i.checked=app[i.dataset.host]);
  if(m.type==="reload" && dirty) api("/api/config").then(c=>{ cfg.laptop.ambient=c.laptop.ambient; if(sel==="__laptop") renderView(); });
  else if((m.type==="shown"||m.type==="reload") && cfg && !dirty && !live) reload();
});
if(!window.chrome?.webview) window.addEventListener("beforeunload", ev=>{ if(dirty){ ev.preventDefault(); ev.returnValue=""; } });
setInterval(()=>{ if(!document.hidden) pollStatus(); }, 1000);
document.addEventListener("keydown",e=>{ if(e.ctrlKey && e.key.toLowerCase()==="s"){ e.preventDefault(); if(dirty) save(); } });

if(location.hash.length>1) sel=location.hash.slice(1);
reload().then(()=>{ requestAnimationFrame(draw); kbFrames(); host({type:"ready"}); });
