// laptop keyboard page
let kb=null, kbT0=performance.now(), kbTimer=null;
function kbPost(body, wait=120){ // changes go to the keyboard at once; sliders are grouped
  kbPost.next={...kbPost.next,...body}; clearTimeout(kbTimer);
  kbTimer=setTimeout(async()=>{ const b=kbPost.next; kbPost.next={}; const r=await api("/api/laptop",b); if(r.error) toast(L("Could not save")); if(b.ambient) host({type:"keyboard"}); }, wait);
}
async function kbFrames(){
  const A=cfg.laptop?.ambient, page=sel==="__laptop";
  if(!A?.on) kbGoal=null;
  if(kb?.effects && !document.hidden && (page || A?.on)) try{
    const f=await api("/api/laptop/frames",{effects:cfg.laptop.effects,t:(performance.now()-kbT0)/1000});
    kbGoal=A?.on?f[A.effect]:null;
    document.querySelectorAll(".fx .tile[data-k]").forEach(x=>{ const c=f[x.dataset.k]; if(c) x.querySelectorAll("i").forEach((i,n)=>{
      const q=cfg.laptop.zones===1?1:n, rgbs=`rgb(${c[q].join(",")})`; i.style.background=rgbs; }); });
  }catch(_){}
  setTimeout(kbFrames,100);
}
async function renderLaptop(v){
  kb=await api("/api/laptop"); if(sel!=="__laptop") return; v.innerHTML="";
  const N=cfg.laptop, A=N.ambient, row3=`<div class="kb${N.zones===1?" one":""}">`;
  header(v,L("Keyboard effects"),L("The laptop keyboard's own light. Claude signals interrupt it, then the effect carries on."));
  if(kb.missing){ v.insertAdjacentHTML("beforeend",`<div class="card">${L("Control Center was not found, so the laptop keyboard cannot be reached. If it is installed, restart the computer and try again.")}</div>`); return; }
  const card=(title,sub)=>{ const c=document.createElement("div"); c.className="card";
    c.innerHTML=`<h2>${title}</h2><div class="meaning">${sub}</div>`; v.appendChild(c); return c; };

  const c=card(L("Choose an effect"),L("The effect you click starts on the keyboard at once and keeps running when Glimt is closed."));
  const g=document.createElement("div"); g.className="fx";
  const pick=(on,key)=>{ A.on=on; if(key) A.effect=key; kbPost({ambient:A},0); renderLaptop(v); };
  const still=document.createElement("div"); still.className="tile"+(A.on?"":" sel");
  still.innerHTML=`${row3}${kb.colors.map(x=>`<i style="background:rgb(${x.join(",")})"></i>`).join("")}</div><div>${L("Steady colour")}</div><div class="sub">${L("No effect, your main colour")}</div>`;
  still.onclick=()=>pick(false); g.appendChild(still);
  for(const f of kb.effects){
    const d=document.createElement("div"); d.className="tile"+(A.on&&A.effect===f.key?" sel":""); d.dataset.k=f.key;
    d.innerHTML=`${row3}<i></i><i></i><i></i></div><div>${f.name}</div><div class="sub">${f.sub}</div>`;
    d.onclick=()=>pick(true,f.key); g.appendChild(d);
  }
  c.appendChild(g);

  if(A.on){
    const f=kb.effects.find(x=>x.key===A.effect), p=N.effects[f.key]??={};
    const s=card(L("{name} settings",{name:f.name}),L("Changes go straight to the keyboard, there is nothing to save."));
    const send=()=>kbPost({effects:N.effects});
    const row=document.createElement("div"); row.className="row"; row.style.marginBottom="12px";
    for(const [k,label] of [["color",L("Colour")],["color2",L("Background colour")]]){ if(!f.defaults[k]) continue;
      const i=document.createElement("input"); i.type="color"; i.value=hex(p[k]||f.defaults[k]); i.oninput=()=>{ p[k]=unhex(i.value); send(); };
      row.append(Object.assign(document.createElement("span"),{textContent:label}),i); }
    s.appendChild(row);
    const keep=dirty, view={speed:p.speed??1,brightness:p.brightness??1}, gr=document.createElement("div"); gr.className="grid";
    const sl=(k,l,a,b,st,h)=>slider(view,k,l,a,b,st,h,()=>{ p[k]=view[k]; send(); if(!keep) setDirty(false); });
    if(f.key!=="music") gr.append(sl("speed",L("Speed"),0.2,3,0.05,""));
    gr.append(sl("brightness",L("Brightness"),0.1,1,0.05,"")); s.appendChild(gr);
    const act=document.createElement("div"); act.className="actions";
    const rs=Object.assign(document.createElement("button"),{textContent:L("Back to default")});
    rs.onclick=()=>{ delete N.effects[f.key]; kbPost({effects:N.effects},0); renderLaptop(v); }; act.appendChild(rs); s.appendChild(act);
  }

  const m=card(L("Main colour"),L("The colour without an effect and after signals. It is shared with Control Center: change it in either place and both follow."));
  const mr=document.createElement("div"); mr.className="row";
  const all=document.createElement("input"); all.type="color"; all.value=hex(kb.colors[1]);
  const put=()=>{ kbPost({colors:kb.colors}); still.querySelectorAll("i").forEach((i,n)=>i.style.background=`rgb(${kb.colors[n].join(",")})`); };
  const parts=[];
  all.oninput=()=>{ kb.colors=[0,1,2].map(()=>unhex(all.value)); parts.forEach(x=>x.value=all.value); put(); };
  mr.append(Object.assign(document.createElement("b"),{textContent:L("All")}),all);
  if(N.zones!==1) [L("Left"),L("Middle"),L("Right")].forEach((n,z)=>{ const i=document.createElement("input"); i.type="color"; i.value=hex(kb.colors[z]); parts.push(i);
    i.oninput=()=>{ kb.colors[z]=unhex(i.value); put(); }; mr.append(Object.assign(document.createElement("span"),{textContent:n}),i); });
  m.appendChild(mr);

  const z=card(L("Sleep"),L("The keyboard light goes out after this time without use. It is shared with Control Center. While an effect runs, using any keyboard or mouse keeps it awake."));
  const zr=document.createElement("div"); zr.className="row";
  const on=document.createElement("label"); on.className="toggle"; on.innerHTML=`<input type="checkbox" ${kb.sleep?"checked":""}> ${L("Sleep on")}`;
  const n=document.createElement("input"); n.type="number"; n.min=5; n.max=3600; n.value=kb.seconds;
  const sleep=()=>{ const x=Math.max(5,Math.min(3600,parseInt(n.value)||30)); kbPost({sleep:on.firstChild.checked,seconds:x},300); };
  on.firstChild.onchange=sleep; n.onchange=()=>{ n.value=Math.max(5,Math.min(3600,parseInt(n.value)||30)); sleep(); };
  zr.append(on,n,Object.assign(document.createElement("span"),{textContent:L("seconds later")}));
  for(const [l,x] of [[L("30 s"),30],[L("1 min"),60],[L("5 min"),300],[L("15 min"),900]]){ const b=Object.assign(document.createElement("button"),{textContent:l}); b.onclick=()=>{ n.value=x; on.firstChild.checked=true; sleep(); }; zr.append(b); }
  z.appendChild(zr);

  const q=card(L("Test the keyboard"),L("Start it when you are ready. The keyboard goes back to normal afterwards."));
  const qr=document.createElement("div"); qr.className="row";
  for(const [l,kind,wait,msg] of [[L("Show the zones"),"zones",3,L("Left red, middle green, right blue")],[L("Test waking it from sleep"),"wake",kb.sleep?kb.seconds+8:3,L("Do not touch the laptop keyboard, it should turn red")]]){
    const b=Object.assign(document.createElement("button"),{textContent:l});
    b.onclick=async()=>{ b.disabled=true; await api("/api/laptop/demo",{kind});
      for(let n=wait;n>0;n--){ b.textContent=`${msg}: ${n}`; await new Promise(r=>setTimeout(r,1000)); }
      b.textContent=msg; setTimeout(()=>{ b.textContent=l; b.disabled=false; },9000); };
    qr.append(b); }
  q.appendChild(qr);

  const o=card(L("Options"),"");
  const or=document.createElement("div"); or.className="row";
  const st=document.createElement("label"); st.className="toggle"; st.innerHTML=`<input type="checkbox" ${kb.startup?"checked":""}> ${L("Start the effect with Windows")}`;
  st.firstChild.onchange=()=>kbPost({startup:st.firstChild.checked},0);
  const one={v:N.zones===1}, tz=document.createElement("label"); tz.className="toggle"; tz.innerHTML=`<input type="checkbox" ${one.v?"checked":""}> ${L("My keyboard has one zone (always a single colour)")}`;
  tz.firstChild.onchange=()=>{ N.zones=tz.firstChild.checked?1:3; markDirty(); save().then(()=>api("/api/laptop",{})).then(()=>renderLaptop(v)); };
  or.append(toggle(N,"enabled",L("Show Claude signals")),toggle(N,"wake",L("Wake it for signals")),st,tz); o.appendChild(or);
  o.appendChild(Object.assign(document.createElement("div"),{className:"hint meaning",textContent:L("The first two options apply once you press Save.")}));
}
