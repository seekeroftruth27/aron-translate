// The health light beside the name: anything wrong, anywhere in the pipe. The server says what it
// sees (aron/health.py: the input, Soniox, the translator, the voice, the outputs, other Arons) on
// the status topic; this page adds what only it can see (the link to the server, the microphone,
// playing the voice). Nothing wrong: no light. Amber: worth a look. Red: broken, and the light says
// what. Click for the list, each with what to do, and Dismiss: the operator has seen it, and it
// stays off this page (and the light) until it changes, or clears and comes back. Kept for this tab
// across a reload. It imports nothing, so any module may report here. The page's markup has its
// parts: healthPill (healthDot, healthTxt, healthN) and healthPanel.
const $=id=>document.getElementById(id);
const pill=$('healthPill'), dot=$('healthDot'), txt=$('healthTxt'), more=$('healthN'), panel=$('healthPanel');
let server=[], local={};
// Dismissed issues, each as key, level and when it began: the same issue going on stays dismissed,
// though its words change ("nothing captioned for 25 min", then 26).
const DISMISS='aron.health.dismissed';
const sig=i=>[i.key,i.level,i.since].join('\u241f');
let dismissed=new Set((()=>{ try{ return JSON.parse(sessionStorage.getItem(DISMISS)||'[]'); }catch{ return []; } })());
function keepDismissed(){
  const now=new Set(issues().map(sig));
  dismissed=new Set([...dismissed].filter(x=>now.has(x)));   // gone, and back later: shown again
  try{ sessionStorage.setItem(DISMISS,JSON.stringify([...dismissed])); }catch{}
}
export function dismiss(i){ dismissed.add(sig(i)); keepDismissed(); render(); }
// What the light shows: every issue but those dismissed.
export function shown(){ return issues().filter(i=>!dismissed.has(sig(i))); }
export let instances={pages:0,others:[]};   // the status part `instances` (aron/instances.py)

export function takeHealth(v){ server=(v&&Array.isArray(v.issues))?v.issues:[]; render(); }
export function takeInstances(v){ if(v&&typeof v==='object') instances=v; }
// What this page alone can see. Setting the same thing again keeps when it began.
export function localIssue(key,level,text,hint){
  const was=local[key];
  if(was&&was.level===level&&was.text===text&&was.hint===(hint||'')) return;
  local[key]={key,level,text,hint:hint||'',since:was&&was.level===level?was.since:Date.now(),here:true};
  render();
}
export function clearLocal(key){ if(local[key]){ delete local[key]; render(); } }
// Another Áron listening, as a phrase for the Start button's question ('' when none).
export function otherListening(){
  const o=(instances.others||[]).filter(x=>x.listening);
  return o.length ? 'Another Áron is listening '+o.map(x=>x.where).join(', ') : '';
}
export function issues(){
  return [...Object.values(local),...server].sort((a,b)=>(a.level==='error'?0:1)-(b.level==='error'?0:1)||a.since-b.since);
}
function ago(since){
  const s=Math.max(0,Math.round((Date.now()-since)/1000));
  return s<60?'just now':s<3600?'for '+Math.round(s/60)+' min':'for '+(s/3600).toFixed(1).replace(/\.0$/,'')+' h';
}
function render(){
  if(server.length||Object.keys(local).length) keepDismissed();
  const all=shown(), worst=all[0];
  pill.hidden=!worst;                                   // nothing wrong: nothing to show
  if(!worst){ openPanel(false); return; }
  pill.className='health '+(worst.level==='error'?'error':'warn');
  dot.className='dot '+(worst.level==='error'?'error':'held');
  txt.textContent=worst.text;
  more.textContent=all.length>1?'+'+(all.length-1):'';
  pill.title=all.map(i=>i.text).join('\n')+'\n(click for what to do)';
  if(!panel.hidden) fill();
}
function fill(){
  const all=shown();
  panel.textContent='';
  for(const i of all){
    const row=document.createElement('div'); row.className='hi';
    const d=document.createElement('span'); d.className='dot '+(i.level==='error'?'error':'held');
    const t=document.createElement('span'); t.className='hit'; t.textContent=i.text;
    row.append(d,t);
    if(i.hint){ const h=document.createElement('span'); h.className='hih'; h.textContent=i.hint; row.appendChild(h); }
    const s=document.createElement('span'); s.className='his';
    s.textContent=(i.level==='error'?'Broken':'Worth a look')+' · '+ago(i.since)+(i.here?' · seen by this page':'');
    const x=document.createElement('button'); x.type='button'; x.className='hid'; x.textContent='Dismiss';
    x.title='Hide this until it changes, or clears and comes back';
    x.addEventListener('click',e=>{ e.stopPropagation(); dismiss(i); });
    s.appendChild(x);
    row.appendChild(s);
    panel.appendChild(row);
  }
}
function openPanel(on){
  panel.hidden=!on; pill.setAttribute('aria-expanded',on?'true':'false');
  if(on) fill();
}
pill.addEventListener('click',e=>{ e.stopPropagation(); openPanel(panel.hidden); });
document.addEventListener('click',e=>{ if(!panel.hidden && !panel.contains(e.target)) openPanel(false); });
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !panel.hidden){ openPanel(false); pill.focus(); } });
setInterval(()=>{ if(!panel.hidden) fill(); },30000);   // "for N min"
render();
