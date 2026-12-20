// the room: every light where it really is
// Drawn in layers so it can follow the screen's full refresh rate: the still parts are painted once,
// the glow is painted small and stretched (it is soft anyway), and only lamps and keys are drawn each frame.
const VW=960, VH=430, GLOW=4, css3=(c,a=1)=>`rgba(${c[0]|0},${c[1]|0},${c[2]|0},${a})`;
const still=matchMedia("(prefers-reduced-motion:reduce)").matches;
let sig={signal:"",text:"",seconds:0}, sigStart=0, kbNow=null, kbGoal=null;
const layer=(w,h)=>Object.assign(document.createElement("canvas"),{width:w,height:h});
const glow=layer(VW/GLOW,VH/GLOW|0), glowDesk=layer(VW/GLOW,VH/GLOW|0), soft=layer(VW/GLOW,VH/GLOW|0);
let back=null, front=null, madeFor="";

function lampGlow(g,x,y,r,c,a,sy=1){
  if(Math.max(c[0],c[1],c[2])<3) return;
  g.setTransform(1/GLOW,0,0,sy/GLOW,x/GLOW,y/GLOW);
  const q=g.createRadialGradient(0,0,0,0,0,r); q.addColorStop(0,css3(c,a)); q.addColorStop(.35,css3(c,a*.42)); q.addColorStop(.7,css3(c,a*.1)); q.addColorStop(1,css3(c,0));
  g.fillStyle=q; g.fillRect(-r,-r,2*r,2*r);
}
const shapes=g=>({
  poly(fill,...p){ g.fillStyle=fill; g.beginPath(); for(let i=0;i<p.length;i+=2) g.lineTo(p[i],p[i+1]); g.closePath(); g.fill(); },
  box(fill,x,y,w,h,r){ g.fillStyle=fill; g.beginPath(); g.roundRect(x,y,w,h,r); g.fill(); } });
const DESK=[170,272,840,272,888,338,122,338];
const shown=k=>!!cfg[k]?.enabled, extras=()=>(cfg.lights||[]).filter(x=>x.enabled!==false).slice(0,4);
const pendant=i=>[[214,118],[112,164],[296,82],[164,66]][i];   // added lights hang as small globes

function furnish(W,H){ // the parts that never change
  back=layer(W,H); front=layer(W,H);
  let g=back.getContext("2d"); g.setTransform(W/VW,0,0,W/VW,0,0);
  const wall=g.createLinearGradient(0,0,0,VH); wall.addColorStop(0,"#20223a"); wall.addColorStop(.86,"#1a1b2d"); wall.addColorStop(.861,"#141523"); wall.addColorStop(1,"#10111d");
  g.fillStyle=wall; g.fillRect(0,0,VW,VH);
  g=front.getContext("2d"); g.setTransform(W/VW,0,0,W/VW,0,0);
  const {poly,box}=shapes(g), lap=shown("laptop");
  if(shown("strip")) box("#2c2f4a",62,15,VW-124,14,7);
  g.fillStyle="#0c0d17"; g.fillRect(462,236,36,40); box("#0c0d17",428,268,104,9,4);
  box("#0c0d17",330,92,300,152,9); box("#262945",337,99,286,138,4);
  if(lap){ poly("#0c0d17",650,194,794,194,800,276,644,276); poly("#23263f",657,200,787,200,792,270,652,270); }
  const top=g.createLinearGradient(0,270,0,338); top.addColorStop(0,"#3a3550"); top.addColorStop(1,"#463f5c"); poly(top,...DESK);
  poly("#12131f",333,288,579,288,594,332,318,332);
  if(lap){ poly("#1d1f31",642,276,802,276,824,334,622,334); poly("#12131f",642,277,802,277,812,313,632,313); poly("#2a2d46",694,316,752,316,755,330,691,330); }
  g.fillStyle="#2b2740"; g.fillRect(122,338,766,11);
  g.fillStyle="#0e0f1a"; g.fillRect(156,353,12,77); g.fillRect(842,353,12,77);
  g.strokeStyle="#0c0d17"; g.lineWidth=2;
  extras().forEach((_,i)=>{ const [x,y]=pendant(i); g.beginPath(); g.moveTo(x,0); g.lineTo(x,y-13); g.stroke(); });
}
// key shapes in perspective: rows get wider towards you. Worked out once, then only coloured.
function keyPlan(cx,y,w1,w2,h,rows,cols,at){
  const out=[], rh=h/rows;
  for(let r=0;r<rows;r++){ const ww=w1+(w2-w1)*(r+.5)/rows, kw=ww/cols; for(let c=0;c<cols;c++) out.push([cx-ww/2+c*kw+.7,y+r*rh+.7,kw-1.4,rh-1.4,at(r,c)]); }
  return out;
}
const far=Math.hypot(10.5*.55,2.5);
const KEYS=keyPlan(456,292,236,262,36,6,22,(r,c)=>Math.hypot((c-10.5)*.55,r-2.5)/far);
const LAPKEYS=keyPlan(722,281,150,166,28,5,14,(r,c)=>c<5?0:c<9?1:2);
function blank(c){ const q=c.getContext("2d"); q.setTransform(1,0,0,1,0,0); q.globalCompositeOperation="source-over"; q.fillStyle="#000"; q.fillRect(0,0,c.width,c.height); q.globalCompositeOperation="lighter"; return q; }

function room(cv, S){
  const k=Math.min(2,window.devicePixelRatio||1), w=cv.clientWidth; if(!w) return;
  const strip=shown("strip"), lap=shown("laptop"), hang=extras();
  const W=Math.round(w*k), H=Math.round(W*VH/VW), want=[W,H,strip,lap,hang.length].join();
  if(madeFor!==want){ furnish(W,H); madeFor=want; }
  if(cv.width!==W||cv.height!==H){ cv.width=W; cv.height=H; }
  // the light on the wall, then the light on the desk top
  const n=14, sw=(VW-140)/n; let q=blank(glow);
  if(strip) for(let i=0;i<n;i++) lampGlow(q,70+(i+.5)*sw,24,235,S.ceil(Math.abs((i+.5)/n-.5)*2),3.1/n,1.05);
  lampGlow(q,480,366,400,S.desk,.6,.22); lampGlow(q,480,352,420,S.desk,.2,.8);
  lampGlow(q,470,296,170,S.keys(.3),.16,.5); if(lap) lampGlow(q,716,290,130,S.lap(1),.26,.6);
  hang.forEach((_,i)=>lampGlow(q,...pendant(i),150,S.other(.15),.42));
  q=soft.getContext("2d"); q.globalCompositeOperation="copy"; q.filter="blur(1.5px)"; q.drawImage(glow,0,0);   // hides the grain that stretching would enlarge
  q=blank(glowDesk);
  if(strip) lampGlow(q,480,272,430,S.ceil(0),.22,.28);
  lampGlow(q,456,312,190,S.keys(.2),.35,.3); if(lap) lampGlow(q,722,306,150,S.lap(1),.45,.4);

  const g=cv.getContext("2d",{alpha:false});
  g.setTransform(W/VW,0,0,W/VW,0,0); g.globalCompositeOperation="source-over"; g.imageSmoothingQuality="high";
  g.drawImage(back,0,0,VW,VH); g.globalCompositeOperation="lighter"; g.drawImage(soft,0,0,VW,VH);
  g.globalCompositeOperation="source-over"; g.drawImage(front,0,0,VW,VH);
  g.save(); g.beginPath(); for(let i=0;i<DESK.length;i+=2) g.lineTo(DESK[i],DESK[i+1]); g.closePath(); g.clip(); g.globalCompositeOperation="lighter"; g.drawImage(glowDesk,0,0,VW,VH); g.restore();
  // the lamps themselves
  const {box}=shapes(g);
  if(strip){ const m=cfg.strip.points||20, s=(VW-140)/m; for(let i=0;i<m;i++) box(css3(lit(S.ceil(Math.abs((i+.5)/m-.5)*2),[58,60,84])),70+i*s+1.5,19,s-3,6,3); }
  for(const p of KEYS){ g.fillStyle=css3(lit(S.keys(p[4]),[40,42,62])); g.fillRect(p[0],p[1],p[2],p[3]); }
  if(lap){ const z=[0,1,2].map(i=>css3(lit(S.lap(i),[40,42,62]))); for(const p of LAPKEYS){ g.fillStyle=z[p[4]]; g.fillRect(p[0],p[1],p[2],p[3]); } }
  hang.forEach((_,i)=>{ const [x,y]=pendant(i); g.fillStyle=css3(lit(S.other(.15),[74,72,98])); g.beginPath(); g.arc(x,y,13,0,7); g.fill(); });
  if(shown("desk")){ box(css3(S.desk,.22),142,346,726,10,5); box(css3(lit(S.desk,[44,46,66])),146,349,718,4,2); }
  g.strokeStyle=g.fillStyle=css3(S.mark,.9); g.lineWidth=7; g.beginPath(); g.arc(480,168,25,0,7); g.stroke(); g.beginPath(); g.arc(480,168,7,0,7); g.fill();
}
const lit=(c,base)=>{ const k=1-Math.max(c[0],c[1],c[2])/255; return [c[0]+base[0]*k,c[1]+base[1]*k,c[2]+base[2]*k]; };  // an unlit lamp still has a body
const toCurve=(c,v,k=1)=>{ v=Math.max(0,Math.min(1,v))**k; return [c[0]*v,c[1]*v,c[2]*v]; }, OFF=[0,0,0];
function scene(key,t){ // the lights while this effect plays, t seconds in
  const e=cfg.effects[key], dur=e.duration||null, gm=cfg.strip?.gamma||1.8, D=cfg.desk, N=cfg.laptop;
  const dv=deskLevel(e,dur,t,key), lv=p=>intensity(e,dur,t,p), lc=N?.colors?.[key]||e.color;
  return { mark:e.color, ceil:p=>toCurve(e.color,lv(p),gm), other:p=>toCurve(e.color,lv(p),1.2),
    keys:p=>shown("keyboard")?toCurve(e.color,lv(p)):OFF,
    desk:shown("desk")?toCurve(e.color,dv,D.gamma):OFF,
    lap:z=>toCurve(lc,N?.zones===1?dv:lv(z===1?.1:.65),N?.gamma||1.4) };
}
const own=z=>{ const c=kbNow||kb?.colors; return c?c[cfg.laptop?.zones===1?1:z]:OFF; };
function quiet(){ // no signal: each light in its own colour
  const D=cfg.desk, rest=shown("desk")&&D.rest_on!==false;
  return { mark:[255,214,170], ceil:()=>[96,80,64], other:()=>[96,80,64], keys:()=>shown("keyboard")?[70,72,100]:OFF, desk:rest?D.rest_color.map(v=>v*D.rest_brightness*.8):OFF, lap:own };
}
const mixC=(a,b,w)=>[a[0]+(b[0]-a[0])*w,a[1]+(b[1]-a[1])*w,a[2]+(b[2]-a[2])*w];
let fade=0, lastSig="wait", lastDraw=0, lastStill="";
function heard(s){ // messages arrive once a second and a little unevenly; keep one steady clock between them
  const start=performance.now()-s.seconds*1000;
  if(s.signal!==sig.signal || Math.abs(start-sigStart)>1200) sigStart=start;
  sig=s;
}
function draw(now){
  requestAnimationFrame(draw);
  const cv=$("#preview"); if(!cv||!cfg||document.hidden||(still&&now-lastDraw<900)) return;
  const dt=Math.min(.2,(now-lastDraw)/1000); lastDraw=now;
  kbNow=!kbGoal?null:!kbNow?kbGoal:kbNow.map((c,i)=>mixC(c,kbGoal[i],Math.min(1,dt*9)));
  if(cfg.effects[sel]){ lastStill=""; const d=cfg.effects[sel].duration; let t=(now-t0)/1000; if(d) t%=d+.8; return room(cv,scene(sel,t)); }
  const on=cfg.effects[sig.signal]; if(on) lastSig=sig.signal;
  fade=Math.max(0,Math.min(1,fade+(on?dt/.5:-dt/.9)));
  const q=quiet();
  if(!fade){ // nothing moves: paint again only when something is different
    const same=JSON.stringify([own(0),own(1),own(2),q.desk,q.keys(),cv.clientWidth,extras().length,shown("strip"),shown("laptop")]);
    if(same===lastStill && cv.dataset.done) return;
    lastStill=same; cv.dataset.done=1; return room(cv,q);
  }
  lastStill="";
  const s=scene(lastSig,Math.max(0,(now-sigStart)/1000-.8)), f=ease(fade);
  room(cv,{ mark:mixC(q.mark,s.mark,f), ceil:p=>mixC(q.ceil(p),s.ceil(p),f), other:p=>mixC(q.other(p),s.other(p),f), keys:p=>mixC(q.keys(p),s.keys(p),f),
    desk:mixC(q.desk,s.desk,f), lap:z=>mixC(q.lap(z),s.lap(z),f) });
}
