// effect math (same as govee_signal.py)
const gauss = (x,w) => Math.exp(-((x/w)**2));
const ease = x => { x=Math.min(1,Math.max(0,x)); return x*x*(3-2*x); };
function intensity(e, dur, t, p){
  if(e.kind==="ripple"){
    const phase = p/e.wavelength - t/e.period;
    const crest = (0.5+0.5*Math.cos(2*Math.PI*phase))**e.sharpness;
    return (e.base+(1-e.base)*crest)*(e.max??1)*ease(t/0.8);
  }
  if(e.kind==="bloom"){
    let v=0;
    for(let k=0;k<e.waves;k++){ const tau=t-k*e.gap; if(tau<=0) continue; const f=tau*e.speed;
      v=Math.max(v, gauss(p-f,e.width), e.fill*(p<f?1:0)*Math.exp(-tau*1.2)); }
    return v*(1-ease((t-(dur-e.fade))/e.fade));
  }
  if(e.kind==="ring"){
    let v=0;
    for(let k=0;k<(e.waves||1);k++){ const tau=t-k*(e.gap||0.6); if(tau<=0) continue; const f=tau*e.speed;
      const pos=e.inward?1-f:f; v=Math.max(v, gauss(p-pos,e.width)*Math.exp(-tau*e.decay)); }
    return v*(1-ease((t-(dur-0.4))/0.4));
  }
  return 0;
}
function rgb(e, dur, t, p, gamma, levels){
  let v = Math.max(0,Math.min(1,intensity(e,dur,t,p)));
  if(levels) v = Math.round(v*levels)/levels;
  v = v**gamma;
  return e.color.map(c=>Math.round(c*v));
}

// the desk LED is one colour at a time: every wave becomes one swell (same as desk_led.py)
function deskLevel(e, dur, t, key=sel){
  const br=cfg.desk?.breath?.[key];
  if(br){ const x=(t/br)%1, lo=cfg.desk.breath_min; return lo+(1-lo)*(x<0.48?ease(x/0.40):1-ease((x-0.48)/0.52)); }
  if(e.kind==="ripple") return intensity(e,dur,t,0.15);
  const n=e.waves||1, gap=e.gap||0.6, rise=Math.min(0.25,gap*0.4); let v=0;
  for(let k=0;k<n;k++){ const tau=t-k*gap; if(tau<=0) continue;
    const fall=Math.max(0.5,gap*0.9)*(k===n-1?1.5:1);
    v=Math.max(v, ease(tau/rise)*(1-ease((tau-rise)/fall))); }
  return v*(1-ease((t-(dur-0.3))/0.3));
}
