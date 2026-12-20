// live colour tuning
const toHsv = ([r,g,b]) => { const M=Math.max(r,g,b), d=M-Math.min(r,g,b);
  let h = !d?0 : M===r?((g-b)/d)%6 : M===g?(b-r)/d+2 : (r-g)/d+4; return [(h*60+360)%360, M?d/M:0, M/255]; };
const fromHsv = (h,s,v) => [5,3,1].map(n=>{ const k=(n+(((h%360)+360)%360)/60)%6; return Math.round(255*v*(1-s*Math.max(0,Math.min(k,4-k,1)))); });
let live=false, liveTimer=null, liveQuiet=null, sending=false, again=false;
const laptopColor = () => cfg.laptop?.colors?.[sel] || cfg.effects[sel].color;
const deskColor = () => cfg.desk?.colors?.[sel] || cfg.effects[sel].color;
async function pushLive(){
  if(!live) return;
  if(sending){ again=true; return; }        // one request at a time, always ending on the newest colour
  sending=true;
  try{ await api("/api/tune",{color:cfg.effects[sel].color, desk_color:deskColor(), laptop_color:laptopColor()}); }catch(_){}
  sending=false;
  if(!live) api("/api/tune_stop",{}); else if(again){ again=false; setTimeout(pushLive,40); }
}
function touched(){ if(!live) return; clearTimeout(liveQuiet); liveQuiet=setTimeout(()=>setLive(false),120000); pushLive(); }
function setLive(on){
  if(on===live) return;
  live=on; clearInterval(liveTimer); clearTimeout(liveQuiet);
  if(on){ liveTimer=setInterval(pushLive,5000); touched(); } else if(!sending) api("/api/tune_stop",{});
  const b=$("#liveBtn"); if(b){ b.textContent=on?L("Stop live tuning"):L("Tune on the lights"); b.classList.toggle("on",on); }
}
function toneSlider(get,set,span){
  // centred on the starting hue, so small moves make small changes
  const [h0,s0]=toHsv(get()), w=document.createElement("input");
  w.type="range"; w.className="hue"; w.min=-span; w.max=span; w.step=0.5; w.value=0;
  const at=d=>fromHsv(h0+d,Math.max(s0,0.02),1), stops=[]; for(let i=0;i<=12;i++) stops.push(hex(at(-span+i*span/6)));
  w.style.background=`linear-gradient(90deg,${stops.join(",")})`;
  w.oninput=()=>set(at(parseFloat(w.value)));
  return w;
}
function renderTune(v){
  const e=cfg.effects[sel], D=cfg.desk??={}; D.colors??={};
  const c=document.createElement("div"); c.className="card"; c.id="tune";
  c.innerHTML=`<h2>${L("Colour")}</h2>
    <div class="meaning">${L("Start live tuning: every light stays on and follows the slider. Save when you like it.")}</div>`;
  const line=(title,get,set,extra)=>{
    const f=document.createElement("div"); f.style.marginTop="14px";
    const r=document.createElement("div"); r.className="row"; r.style.marginBottom="8px";
    const pick=document.createElement("input"); pick.type="color"; pick.title=L("Pick a colour"); pick.value=hex(get());
    const num=Object.assign(document.createElement("span"),{className:"live",textContent:get().join(", ")});
    const put=x=>{ set(x); pick.value=hex(x); num.textContent=x.join(", "); markDirty(); renderNav(); touched(); };
    const tone=toneSlider(get,put,40);
    pick.oninput=()=>put(unhex(pick.value));
    r.append(Object.assign(document.createElement("b"),{textContent:title}), pick, num); if(extra) r.append(extra);
    f.append(r,tone); c.appendChild(f);
  };
  line(L("All lights"), ()=>e.color, x=>{ e.color=x; });
  const same=Object.assign(document.createElement("button"),{textContent:L("Use the same colour")});
  same.onclick=()=>{ delete D.colors[sel]; markDirty(); touched(); renderView(); };
  if(D.enabled) line(L("Desk LED"), deskColor, x=>{ D.colors[sel]=x; }, same);
  const N=cfg.laptop; if(N?.enabled){
    N.colors ??= {};
    const eq=Object.assign(document.createElement("button"),{textContent:L("Use the same colour")});
    eq.onclick=()=>{ delete N.colors[sel]; markDirty(); touched(); renderView(); };
    line(L("Laptop keyboard"), laptopColor, x=>{ N.colors[sel]=x; }, eq);
  }
  const a=document.createElement("div"); a.className="actions";
  const b=Object.assign(document.createElement("button"),{id:"liveBtn",className:live?"on":"",textContent:live?L("Stop live tuning"):L("Tune on the lights")});
  b.onclick=()=>setLive(!live); a.appendChild(b); c.appendChild(a); v.appendChild(c);
}
