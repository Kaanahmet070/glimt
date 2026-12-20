// UI
const ICON={ lamp:'<path d="M6 13.5h4M8 1.5a4.2 4.2 0 0 0-2.5 7.6c.4.4.6.9.6 1.6h3.8c0-.7.2-1.2.6-1.6A4.2 4.2 0 0 0 8 1.5z"/>', room:'<path d="M2 3h12M2 9h12M4 9v5M12 9v5M6 6h4"/>', keys:'<rect x="1.5" y="4" width="13" height="8" rx="1.5"/><path d="M4 7h.01M7 7h.01M10 7h.01M12 7h.01M5 9.7h6"/>',
  gear:'<path d="M2 5h7M12 5h2M2 11h2M7 11h7"/><circle cx="10.5" cy="5" r="1.6"/><circle cx="5.5" cy="11" r="1.6"/>' };
const icon=k=>`<svg class="ico" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">${ICON[k]}</svg>`;
function go(to){ if(to.startsWith("__")) setLive(false); sel=to; t0=performance.now(); renderNav(); renderView(); $("#view").scrollTop=0; touched(); }
function renderNav(){
  const nav=$("#nav");
  nav.innerHTML=`<div class="brand"><svg viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="10.5" fill="none" stroke="#ffd6aa" stroke-width="3.6"/><circle cx="15" cy="15" r="3" fill="#ff9646"/></svg>Glimt</div>`;
  const add=(key,mark,name)=>{ const b=document.createElement("button"); b.className="item"+(sel===key?" sel":""); if(sel===key) b.setAttribute("aria-current","page");
    b.innerHTML=mark+`<span>${name}</span>`; b.onclick=()=>go(key); nav.appendChild(b); };
  add("__home",icon("room"),L("Room"));
  add("__lights",icon("lamp"),L("Lights"));
  if(cfg.laptop?.enabled) add("__laptop",icon("keys"),L("Keyboard effects"));
  add("__settings",icon("gear"),L("Settings"));
  nav.appendChild(Object.assign(document.createElement("h3"),{textContent:L("Claude signals")}));
  for(const f of EFFECTS) if(cfg.effects[f.key]) add(f.key,`<i class="sw" style="border-color:${hex(cfg.effects[f.key].color)}"></i>`,f.name);
  const l=document.createElement("div"); l.className="lang"; l.setAttribute("role","group"); l.setAttribute("aria-label","Language / Dil");
  for(const [k,name] of [["en","English"],["tr","Türkçe"]]){ const b=btn(k.toUpperCase(),()=>setLang(k),k===LANG?"sel":""); b.title=name; b.lang=k; b.setAttribute("aria-pressed",k===LANG); l.appendChild(b); }
  nav.appendChild(l);
}
function header(v,title,sub,...buttons){
  const d=document.createElement("div"); d.className="head"; d.innerHTML=`<div><h1>${title}</h1><p class="lead">${sub}</p></div>`;
  const r=document.createElement("div"); r.className="row"; r.append(...buttons); d.append(r); v.appendChild(d); return d;
}
function roomView(v,label){
  const cv=document.createElement("canvas"); cv.id="preview"; cv.width=VW; cv.height=VH; cv.setAttribute("role","img"); cv.setAttribute("aria-label",label); v.appendChild(cv);
}
const btn=(text,fn,cls="")=>Object.assign(document.createElement("button"),{textContent:text,className:cls,onclick:fn});
