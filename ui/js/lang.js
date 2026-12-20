// The interface is written in English; turkish.js holds the Turkish for every text passed to L().
// Adding a language: make another file like turkish.js, then list it here and in engine/common.py.
const LANG = document.documentElement.lang === "tr" ? "tr" : "en";
const L = (text, put={}) => ((LANG==="tr" && TURKISH[text]) || text).replace(/\{(\w+)\}/g, (_,k)=>put[k]);
async function setLang(to){
  if(to===LANG) return;
  if(dirty) return toast(L("Save or undo your changes first"));
  setLive(false); await api("/api/lang",{lang:to}); host({type:"lang",text:to});
  location.hash=sel; location.reload();
}
