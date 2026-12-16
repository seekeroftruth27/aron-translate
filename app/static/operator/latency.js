// How long things take: each stage's latency, and the time from the microphone to the wall,
// word by word, from the projectors' receipts. The header's stage line and the Diagnostics
// panel show them.
import {$, diagChart, diagLat, inkLat} from './dom.js';
import {diagOpen, log} from './diag.js';
import {CACHE, cacheRow, nativeMode, renderRouterLight, routerOn, setTip} from './lights.js';
import {caps} from './caps.js';
import {engHere} from './transcript.js';

// ---- latency metrics -------------------------------------------------------
// The pipe has three cloud stages and one deliberate wait, and until now only
// the translator reported a number. These five do the rest, each measured at the
// only place that can actually see it: the STT lag and the assembler hold are
// browser-side facts, the TTS answer time is a server-side one (only the server
// can tell the provider's wait apart from the queue in front of it — see
// _tts_chunk_lines), and the translate legs are the browser timing its own
// request. They are kept here rather than on the server because four of the five
// only exist in the browser, and a metric panel split across two processes is a
// panel nobody reads.
//
// Averages run over the last LAT_WINDOW samples, not the whole run. A cumulative
// mean spends a service slowly forgetting how to move: one bad stretch early on
// sits in the number for an hour, and a change made at the desk takes hundreds of
// samples to show through. A window answers "how is it going NOW", which is the
// question actually being asked of it.
export const LAT_WINDOW=30;
export const LAT={};                     // key -> {win:[recent ms], n, last}
// Router counts since Clear. An expired check records no latency (it has none to
// give), so the averages alone would look healthy while every check ran out --
// 'slow' of 'checks' is the figure that says so.
// earAsk / earGot: sent-on segments that asked for an ear's reading / got one in time.
export const RT={checks:0,slow:0,sent:0,why:{},mtFail:0,earAsk:0,earGot:0};
export function noteLat(key,ms){
  // A missing timestamp arrives as NaN (and a clock that went backwards as a
  // negative). Drop both rather than let one poison an average for 30 samples.
  if(!(isFinite(ms)&&ms>=0)) return;
  const st=LAT[key]||(LAT[key]={win:[],n:0,last:0});
  st.last=ms; st.n++;
  st.win.push(ms); if(st.win.length>LAT_WINDOW) st.win.shift();
  scheduleLatRender();
}
export function resetLat(){
  // Cleared with the captions, because the two are one gesture: Clear means "this
  // run starts here", and an average that carried across it would describe a
  // service nobody is looking at any more. Deliberately NOT tied to Stop/Start —
  // a socket dropping and coming back mid-service should not cost the operator
  // their baseline.
  for(const k of Object.keys(LAT)) delete LAT[k];
  Object.assign(RT,{checks:0,slow:0,sent:0,why:{},mtFail:0,earAsk:0,earGot:0});
  CACHE.win=[]; CACHE.n=0; CACHE.last=null;
  resetInk();
  renderStageLat(); renderLatency();
}
function latAvg(k){ const st=LAT[k]; if(!st||!st.win.length) return null;
                    return st.win.reduce((a,b)=>a+b,0)/st.win.length; }
function latLast(k){ const st=LAT[k]; return st&&st.n?st.last:null; }
function latN(k){ const st=LAT[k]; return st?st.n:0; }
let latRenderTimer=null;
export function scheduleLatRender(){
  // STT lag lands on every Soniox message — several a second. Repainting that
  // often costs more than the numbers are worth and makes them unreadable
  // besides, so both readouts settle at a legible 2-3 Hz. Not conditional on the
  // Debug panel any more: the stage boxes carry these too, and they are on
  // screen whether or not anybody has opened Debug.
  if(latRenderTimer) return;
  latRenderTimer=setTimeout(()=>{ latRenderTimer=null; renderStageLat(); renderLatency(); },400);
}
// ---- mic -> wall, per word ---------------------------------------------------
// The number the room actually lives with: from a word leaving the speaker's
// mouth to its translation being drawn on the LOCAL projector. It crosses every
// stage above, so it is measured end to end rather than summed:
//   spoken  the word's audio end on Soniox's clock, converted to wall time as
//           it arrives (sxEpoch) -- the same definition as the lab's
//           per-word latency (validation/scripts/wet_ink_eval.py), so a live
//           figure and a replay figure are the same kind of number;
//   landed  the caption for it exists in this window (the LLM's final, or
//           Soniox's own translation under "none, fast");
//   wall    the projector window drew it -- its own receipt, sent from inside
//           the typewriter (projector.html reportInk), so the reveal pace and
//           line hold are counted, not modelled.
// A caption does not translate word for word, so source word j of n is charged
// to the target word at the same fraction of the caption, (j+0.5)/n; the first
// and last words of every caption are exact.
// Only a projector window on THIS machine can send receipts. With none open
// the wall rows stay empty and the header falls back to mic -> caption, under
// that name.
const WORD_WIN_MS=120000;          // the dashboard window: "how is it going NOW"
const WORD_ALL_MAX=50000;          // since Clear, for the post-service figure
const WLAT={};                     // key -> {win:[[at,ms]], all:[ms]}
export const epochNow=()=>performance.timeOrigin+performance.now();
function noteWord(key,ms){
  if(!(isFinite(ms)&&ms>=0)) return;
  const st=WLAT[key]||(WLAT[key]={win:[],all:[]});
  st.win.push([performance.now(),ms]);
  st.all.push(ms); if(st.all.length>WORD_ALL_MAX) st.all.shift();
  scheduleLatRender();
}
// {n, avg, p50, p90} over the window (or, with `all`, since Clear), or null.
// Percentiles are taken the lab's way (sorted[floor(p*n)]).
function wStats(key,all){
  const st=WLAT[key]; if(!st) return null;
  const cut=performance.now()-WORD_WIN_MS;
  while(st.win.length && st.win[0][0]<cut) st.win.shift();
  const a=(all?st.all:st.win.map(x=>x[1])).slice().sort((x,y)=>x-y), n=a.length;
  if(!n) return null;
  const q=p=>a[Math.min(n-1,Math.floor(p*n))];
  return {n, avg:a.reduce((x,y)=>x+y,0)/n, p50:q(.5), p90:q(.9)};
}
// One entry per caption on its way to the wall. Registered at dispatch with the
// source words' spoken times; `m` (target words) arrives when the caption lands;
// `fin[t]` is when target word t was drawn. Dropped once every word is scored,
// or when it ages out (see inkGC).
const INK=new Map();   // segId -> {spoken, scored, m, landed, fin, born}
const INK_TTL_MS=90000;
let inkNotShown=0, inkReceiptAt=0;
export function inkSeg(id,spoken){
  if(!id || INK.has(id) || !spoken || !spoken.some(x=>x!=null)) return;
  INK.set(id,{spoken, scored:spoken.map(x=>x==null), m:null, landed:0, fin:[], born:performance.now()});
  inkGC();
}
export function inkLanded(id,text){
  const k=INK.get(id); if(!k || k.m!=null) return;
  const m=(String(text||'').match(/\S+/g)||[]).length;
  if(!m){ INK.delete(id); return; }
  k.m=m; k.landed=epochNow();
  for(const w of k.spoken) if(w!=null) noteWord('w_cap',k.landed-w);
  inkScore(id,k);
}
function inkScore(id,k){
  if(k.m==null) return;
  const n=k.spoken.length; let left=0;
  for(let j=0;j<n;j++){
    if(k.scored[j]) continue;
    const f=k.fin[Math.min(k.m-1,Math.floor((j+.5)*k.m/n))];
    if(f==null){ left++; continue; }
    k.scored[j]=true;
    const s=k.spoken[j];
    noteWord('w_wall',f-s);
    noteWord('w_reveal',f-k.landed);
  }
  if(!left) INK.delete(id);
}
// A caption that never finished reaching the wall. Its unscored words count as
// "not shown" only when a projector has been reporting since the caption
// landed -- with no wall to watch, silence proves nothing.
function inkGC(){
  const old=performance.now()-INK_TTL_MS;
  for(const [id,k] of INK){
    if(k.born>=old) continue;
    if(k.m!=null && inkReceiptAt>k.landed) inkNotShown+=k.scored.filter(x=>!x).length;
    INK.delete(id);
  }
}
export function onInkReceipt(r){
  inkReceiptAt=+r.at||epochNow();
  for(const [id,si] of (r.segs||[])){
    const k=INK.get(id); if(!k) continue;
    if(k.fin[si]==null) k.fin[si]=inkReceiptAt;
  }
  for(const [id] of (r.segs||[])){ const k=INK.get(id); if(k) inkScore(id,k); }
}
function resetInk(){
  // Summed up in the log first: a Clear is where a service (or a stretch of
  // one) ends, and this is the figure worth comparing Sunday to Sunday.
  const w=wStats('w_wall',true), c=wStats('w_cap',true);
  const f=v=>(v/1000).toFixed(2)+'s';
  if(w) log('info','since clear: mic → wall p50 '+f(w.p50)+' · p90 '+f(w.p90)+' · avg '+f(w.avg)+' ('+w.n+' words'
            +(inkNotShown?', '+inkNotShown+' not shown':'')+')');
  else if(c) log('info','since clear: mic → caption p50 '+f(c.p50)+' · p90 '+f(c.p90)+' · avg '+f(c.avg)+' ('+c.n+' words; no local projector open)');
  for(const k of Object.keys(WLAT)) delete WLAT[k];
  INK.clear(); inkNotShown=0; inkReceiptAt=0;
}
// Sub-second in ms, past that in seconds: 1840ms is a number to read digit by
// digit, 1.84s is a number you feel.
const _fmtMs=v=>v>=1000?(v/1000).toFixed(2)+'s':Math.round(v)+'ms';
const _lat=v=>(v==null?'—':_fmtMs(v)).padStart(7);
const _side=(label,v)=>v==null?'':'   '+label+' '+_lat(v).trim();
// Which trigger actually dispatched each unit. This decides whether the Soniox
// endpoint knobs are even relevant to a given service: 'endpoint' means Soniox's
// own '<end>' won the race and tuning it will move the caption, while 'idle' or
// 'hardidle' mean the browser's backstop timer got there first and the knobs are
// being overruled by the Pace bar instead.
export const REASONS={};
export function noteReason(r){ if(r) REASONS[r]=(REASONS[r]||0)+1; }
function reasonSummary(){
  const ks=Object.keys(REASONS).sort((a,b)=>REASONS[b]-REASONS[a]);
  if(!ks.length) return '';
  const total=ks.reduce((n,k)=>n+REASONS[k],0);
  return ks.map(k=>k+' '+Math.round(100*REASONS[k]/total)+'%').join('  ');
}
function latRow(label,key,extra){
  return label.padEnd(15)+_lat(latLast(key))+_lat(latAvg(key))
        +String(latN(key)?'  x'+latN(key):'').padEnd(8)+(extra||'');
}
// Each light's tooltip carries its stage's averages -- averages only, and
// nothing until the stage has a sample -- and the translator's light shows the
// backlog, the one figure that can say "falling behind" while every average still
// looks healthy (averages only count the calls that actually happened, so a
// translator that has stopped dispatching reports its last good numbers forever).
const _avg=k=>{ const v=latAvg(k); return v==null?null:_fmtMs(v); };
function statTip(pairs,tail){
  const got=pairs.filter(p=>p[1]!=null);
  const avg=got.length ? 'avg  '+got.map(p=>p[0]+' '+p[1]).join(' · ') : '';
  return avg+(tail?(avg?'\n':'')+tail:'');
}
// Decision Router counts since Clear. Expired checks past 1 in 10 turn its light
// amber: it is then mostly showing Soniox unchecked.
export function routerSlow(){ return RT.slow*10>RT.checks; }
function routerTally(){ return 'sent on '+RT.sent+'/'+RT.checks+' · expired '+RT.slow; }
export function renderStageLat(){
  setTip('lpStt',statTip([['lag',_avg('stt')],['hold',_avg('accum')]]));
  setTip('lpRouter',routerOn()
    ? statTip([['check',_avg('route')],['hold',_avg('route_hold')]],RT.checks?routerTally():'') : '');
  setTip('lpMt',statTip(routerOn() ? [['Soniox translation',_avg('sxmt')],['sent-on first word',_avg('mt')]]
                      : nativeMode() ? [['Soniox translation',_avg('sxmt')]]
                                     : [['first word',_avg('mt')],['call held',_avg('mt_total')]]));
  const waiting=(engHere&&engHere.waiting)||0, q=$('mtQueue');
  q.textContent=waiting?'· '+waiting+' waiting':'';
  q.classList.toggle('warn',waiting>=3);             // as the server's log says it (aron/pipeline/pump.py)
  // Queue time only once there IS one: normally every clip walks straight into a
  // free slot, and a permanent "queued 0ms" would train the eye to skip it.
  const tq=latAvg('tts_queue');
  setTip('lpTts',statTip([['first byte',_avg('tts')],['queued',(tq!=null&&tq>=5)?_avg('tts_queue'):null]]));
  renderRouterLight();
  renderInkLat();
}
// At the end of the line under the ribbon (Pace, Voice, Wall): mic -> wall, the one
// figure that spans every stage and both translators. p50 is the typical word, p90
// the slow tail the room notices, avg what a stage change moves (left out where the
// line has no room). Falls back to mic -> caption, and says so, while no local
// projector window is reporting.
const _sec=v=>(v/1000).toFixed(1)+'s';
function inkTriple(st){ return '<span class="p50">p50 </span><b>'+_sec(st.p50)+'</b> · p90 <b>'+_sec(st.p90)+'</b><span class="avg"> · avg <b>'+_sec(st.avg)+'</b></span>'; }
function renderInkLat(){
  const w=wStats('w_wall'), c=wStats('w_cap');
  let h='';
  if(w){
    h='mic → wall&nbsp; '+inkTriple(w);
    inkLat.title='Per word, last 2 minutes: spoken → shown on the projector. p50 the typical word, p90 the slow ones, then the average.';
  } else if(c){
    h='mic → caption&nbsp; '+inkTriple(c);
    inkLat.title='Per word, last 2 minutes: spoken → translated (p50 the typical word, p90 the slow ones, then the average). Open Project to time it to the wall.';
  }
  inkLat.innerHTML=h;
}
export function renderLatency(){
  if(!diagOpen) return;
  const q=latAvg('tts_queue');
  diagLat.textContent=
     // Built with the same padding as the rows, so the columns cannot drift apart
     // when a label or a width is edited later.
     'latency'.padEnd(15)+'last'.padStart(7)+'avg'.padStart(7)
      +'  n'.padEnd(8)+'(avg = last '+LAT_WINDOW+')\n'
    +latRow('STT lag','stt',
            LAT.stt?'':'   waiting for timestamped tokens')+'\n'
    +latRow('Assembler hold','accum')+'\n'
    +latRow('  of which tail','tail','   silence waited out before dispatch')+'\n'
    +latRow('Translate','mt',_side('call held',latAvg('mt_total')))+'\n'
    +(latN('sxmt')?latRow('Soniox transl.','sxmt','   source final → its translation final')+'\n':'')
    +(RT.checks?latRow('Router check','route',_side('server',latAvg('route_srv'))
                       +'   expired '+RT.slow+'/'+RT.checks+' (cap '+(+caps.router_timeout_ms||1200)+'ms)')+'\n'
               +latRow('Router hold','route_hold','   segment final → caption (check + sent-on translation)')+'\n'
               +'router'.padEnd(15)+'sent on '+RT.sent+'/'+RT.checks
               +(RT.sent?' ('+Object.entries(RT.why).map(([k,n])=>k+' '+n).join(', ')+')':'')
               +(RT.mtFail?' · translator failed '+RT.mtFail:'')
               +(RT.earAsk?' · ear reading in time '+RT.earGot+'/'+RT.earAsk:'')+'\n':'')
    +latRow('Voice 1st byte','tts',(q!=null&&q>=5)?_side('queued',q):'')+'\n'
    +latRow('Unit end→audio','e2e',_side('→ caption',latAvg('e2e_cap')))+'\n'
    +cacheRow()+'\n\n'
    +inkTable()
    +(reasonSummary()?'\n'+'dispatched by'.padEnd(15)+reasonSummary():'');
  renderLatencyChart();
}
// A to-scale picture of the SAME stage averages printed above: one bar per stage,
// width proportional to its milliseconds, so the widest bar is the stage to look
// at. It reads ONLY the LAT ring buffers the pipeline already fills (latAvg) --
// no new timestamps, no marks on the hot path -- and runs only from renderLatency
// (which already returns early unless Debug is open, and is throttled to ~2-3 Hz).
// So it is a pure view: the live audio→STT→translate→caption→voice path is untouched.
function renderLatencyChart(){
  if(!diagChart) return;
  const stages=[
    ['STT lag','stt','var(--text-2)'],
    ['Assembler hold','accum','var(--gold)'],
    ['Translate 1st word','mt','var(--accent-text)'],
    ['  call held','mt_total','var(--accent-text)'],
    ...(latN('sxmt')?[['Soniox transl.','sxmt','var(--accent-text)']]:[]),
    ...(latN('route')?[['Router check','route','var(--gold)']]:[]),
    ...(latN('route_hold')?[['Router hold','route_hold','var(--gold)']]:[]),
    ...(latN('tts')?[['Voice 1st byte','tts','var(--ok)']]:[]),
    ['Unit end→audio','e2e','var(--warn)'],
  ].map(([l,k,c])=>({l,k,c,ms:latAvg(k)})).filter(s=>s.ms!=null);
  if(!stages.length){ diagChart.innerHTML=''; return; }
  const max=Math.max(1,...stages.map(s=>s.ms));
  const fmt=ms=> ms>=1000 ? (ms/1000).toFixed(2)+' s' : Math.round(ms)+' ms';
  const MAXPX=240;   // the longest stage's bar; the rest scale against it
  diagChart.innerHTML = stages.map(s=>
    '<div class="lcrow"><span class="lclabel">'+s.l.trim()+'</span>'
    +'<span class="lcbar" style="width:'+Math.max(2,Math.round(s.ms/max*MAXPX))+'px;background:'+s.c+'"></span>'
    +'<span class="lcval">'+fmt(s.ms)+'</span></div>'
  ).join('')
  + '<div class="lcnote">bars to scale · avg of last '+LAT_WINDOW
    +' · the widest is where to look</div>';
}
// Per word, spoken -> ..., over the dashboard window and since Clear side by
// side. The rows are meant to add up: caption + reveal ~ wall, word by word.
function inkTable(){
  const cols=st=>st?_lat(st.p50)+_lat(st.p90)+_lat(st.avg):_lat(null)+_lat(null)+_lat(null);
  const row=(label,key,note)=>{
    const a=wStats(key), b=wStats(key,true);
    return label.padEnd(15)+cols(a)+'  |'+cols(b)+('  x'+(b?b.n:0)).padEnd(9)+(note||'')+'\n';
  };
  const any=['w_wall','w_cap'].some(k=>WLAT[k]&&WLAT[k].all.length);
  let out='per word'.padEnd(15)+'p50'.padStart(7)+'p90'.padStart(7)+'avg'.padStart(7)
         +'  |'+'p50'.padStart(7)+'p90'.padStart(7)+'avg'.padStart(7)+'  (last 2 min | since clear)\n';
  if(!any) return out+'  waiting for a caption with timed words';
  out+=row('Mic → wall','w_wall',inkReceiptAt?'':'   no projector window open on this machine')
     +row('Mic → caption','w_cap','   caption exists in this window')
     +row('  wall reveal','w_reveal','   caption → drawn (typewriter, line hold)');
  const shown=WLAT.w_wall?WLAT.w_wall.all.length:0;
  if(inkNotShown) out+='not shown'.padEnd(15)+String(inkNotShown).padStart(7)+' words ('
                      +Math.round(100*inkNotShown/(inkNotShown+shown))+'%)   captioned but never drawn\n';
  return out.replace(/\n$/,'');
}
