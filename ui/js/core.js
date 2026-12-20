const EFFECTS = [
  { key:"wait",        name:L("Waiting"),          sub:L("Claude needs permission or an answer; it lasts until you reply") },
  { key:"wait_urgent", name:L("Waiting, urgent"),     sub:L("Claude has had no answer for a while") },
  { key:"wait_late",   name:L("Waiting, late"),      sub:L("Claude has had no answer for a very long time") },
  { key:"done",        name:L("Finished"),         sub:L("Claude completed the task") },
  { key:"ack",         name:L("Message received"),     sub:L("Claude got your message and started working") },
  { key:"error",       name:L("Error"),             sub:L("Claude stopped because of an error") },
];
const DESK_STATES = {
  connected:L("Connected to this computer (iStrip+ cannot connect now)"), searching:L("Searching…"),
  absent:L("Not found: it is off or your phone is using it. Glimt will try again."),
  paused:L("Released to your phone"), idle:L("Idle, your phone can connect"), off:L("Idle, your phone can connect"),
};
// slider definitions per effect kind: [key, label, min, max, step, hint]
const PARAMS = {
  ripple: [
    ["period",L("Wave time (s)"),0.3,5,0.05,L("Lower = faster waves")],
    ["wavelength",L("Wave length"),0.15,1.5,0.01,L("Lower = rings closer together")],
    ["sharpness",L("Sharpness"),1,8,0.1,L("Higher = thin, clear rings")],
    ["base",L("Base brightness"),0,0.5,0.01,L("Light left between waves")],
    ["max",L("Highest brightness"),0.1,1,0.01,""],
  ],
  bloom: [
    ["duration",L("Total time (s)"),1,8,0.1,""],
    ["waves",L("Number of waves"),1,5,1,""],
    ["gap",L("Time between waves (s)"),0.1,2,0.05,""],
    ["speed",L("Spreading speed"),0.3,4,0.05,""],
    ["width",L("Wave width"),0.05,0.6,0.01,""],
    ["fill",L("Fill"),0,1,0.01,L("Colour left behind the wave")],
    ["fade",L("Fade time (s)"),0.2,3,0.05,""],
  ],
  ring: [
    ["duration",L("Total time (s)"),0.5,6,0.1,""],
    ["waves",L("Number of rings"),1,15,1,""],
    ["gap",L("Time between rings (s)"),0.1,2,0.05,""],
    ["speed",L("Speed"),0.3,4,0.05,""],
    ["width",L("Ring width"),0.05,0.6,0.01,""],
    ["decay",L("Decay"),0,4,0.05,L("Higher = rings vanish sooner")],
  ],
};

let cfg = null, sel = "__home", dirty = false, t0 = performance.now();

const $ = s => document.querySelector(s);
const api = (path, body) => fetch(path, body === undefined ? {} : {
  method:"POST", headers:{"Content-Type":"application/json","X-Panel":"1"}, body:JSON.stringify(body)
}).then(r => r.json());
const toast = msg => { const t=$("#toast"); t.textContent=msg; t.classList.add("show"); clearTimeout(t._h); t._h=setTimeout(()=>t.classList.remove("show"),1800); };
const hex = c => "#"+c.map(v=>v.toString(16).padStart(2,"0")).join("");
const unhex = h => [1,3,5].map(i=>parseInt(h.substr(i,2),16));
const host = m => window.chrome?.webview?.postMessage(m);   // Glimt.exe, when the page runs inside it
function setDirty(on){ dirty=on; $("#bar").classList.toggle("show",on); host({type:"dirty",value:on}); }
function markDirty(){ if(!dirty) setDirty(true); }
