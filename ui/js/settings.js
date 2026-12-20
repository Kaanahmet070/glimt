// settings page
function renderSettings(v){
  const w=cfg.wait, q=cfg.quiet_hours, card=title=>{ const c=document.createElement("div"); c.className="card"; c.innerHTML=`<h2>${title}</h2>`; v.appendChild(c); return c; };
  header(v,L("Settings"),L("Waiting times, quiet hours and Glimt itself."));
  const link=card("Claude Code"); api("/api/claude").then(s=>claudeCard(link,s.state));
  if(app){
    const a=card(L("App")), r=document.createElement("div"); r.className="row";
    for(const [key,label] of [["startup",L("Start in the background with Windows")],["tray",L("Stay next to the clock when the window closes")]]){
      const l=document.createElement("label"); l.className="toggle"; l.innerHTML=`<input type="checkbox" data-host="${key}" ${app[key]?"checked":""}> ${label}`;
      l.firstChild.onchange=e=>host({type:key,value:e.target.checked}); r.append(l); }
    const s=document.createElement("div"); s.className="actions"; s.append(btn(L("Add to the desktop and Start menu"),()=>{ host({type:"shortcuts"}); toast(L("Shortcuts added")); })); a.append(r,s);
  }
  const g=document.createElement("div"); g.className="grid";
  g.append(slider(w,"calm_seconds",L("Urgent wave after (s)"),10,900,5,L("Without an answer for this long, the wave speeds up")),
           slider(w,"urgent_minutes",L("Late (red) wave after (min)"),1,180,1,L("This long after the urgent wave")));
  card(L("Waiting times")).appendChild(g);

  const r2=document.createElement("div"); r2.className="row"; r2.append(Object.assign(toggle(q,"enabled",L("On"))));
  for(const key of ["start","end"]){ const i=document.createElement("input"); i.type="time"; i.value=q[key]; i.oninput=()=>{ q[key]=i.value; markDirty(); };
    const l=document.createElement("label"); l.className="row"; l.append(key==="start"?L("From"):L("To"),i); r2.append(l); }
  card(L("Quiet hours")).appendChild(r2);

  const l=card(L("Try the signals"));
  l.insertAdjacentHTML("beforeend",`<div class="meaning">${L("Sends a real signal, as if it came from Claude. Waiting lasts until you end it.")}</div>
    <div class="actions"><button data-a="ack">${L("Message received")}</button><button data-a="done">${L("Finished")}</button><button data-a="error">${L("Error")}</button><button data-a="wait">${L("Start waiting")}</button><button data-a="restore">${L("End waiting")}</button></div>`);
  l.querySelectorAll("button").forEach(b=>b.onclick=()=>api("/api/send",{action:b.dataset.a}).then(()=>toast(L("Sent"))));
  renderVersion(card(""));
}
async function renderVersion(c){
  const now=(await api("/api/version")).version, say=document.createElement("div"); say.className="meaning"; say.textContent=L("Glimt looks for a new version only when you ask.");
  c.querySelector("h2").textContent=L("Version {v}",{v:now});
  const r=document.createElement("div"); r.className="row"; c.append(say,r);
  const look=btn(L("Check for updates"),async()=>{
    look.disabled=true; const u=await api("/api/update"); look.disabled=false;
    say.textContent=u.error?L("The newest version could not be read. Check your internet connection and try again."):u.newer?L("Version {v} is ready. Your settings are kept when you update.",{v:u.latest}):L("You have the newest version.");
    if(u.newer && !r.querySelector(".primary")) r.append(btn(L("Open the download page"),()=>openPage("releases"),"primary"));
  });
  r.append(look);
}
