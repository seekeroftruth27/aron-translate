// How long things take: each stage's latency, and the time from the microphone to the wall,
// word by word, from the projectors' receipts. The header's stage line and the Diagnostics
// panel show them.
import {$, diagChart, diagLat, inkLat} from './dom.js';
import {diagOpen} from './diag.js';
import {setCacheLight, nativeMode, renderRouterLight, routerOn, setTip} from './lights.js';
import {caps} from './caps.js';
import {engHere} from './transcript.js';

// These summaries also back the downloadable record. Reopening a tab keeps the same baseline.
export let LAT={}, REASONS={}, LAT_WINDOW=30;
export const RT={checks:0,slow:0,sent:0,why:{},mtFail:0,earAsk:0,earGot:0};
let cache={}, WLAT={}, inkReceiptAt=0, inkNotShown=0;
export const epochNow=()=>performance.timeOrigin+performance.now();
export function takeLatency(d){
  cache=d.cache||{}; setCacheLight(cache);
  LAT=d.stages; REASONS=d.reasons; LAT_WINDOW=d.window; WLAT=d.words;
  inkReceiptAt=d.receipt; inkNotShown=d.missing;
  scheduleLatRender();
}
function cacheRow(){
  const c=cache.last;
  const rate=cache.reported ? Math.round(100*cache.hits/cache.reported)+'% hit' : '—';
  const note=!cache.n ? 'no translation yet' : !c ? 'not reported by this call'
    : c.state==='hit' ? c.read+' of '+c.prompt+' prompt tokens from cache'
    : c.state==='write' ? c.write+' tokens written' : c.prompt+' prompt tokens at full price';
  return 'Prompt cache'.padEnd(15)+(c?.state||'—').padStart(7)+rate.padStart(9)
        +(cache.n?'  x'+cache.n:'').padEnd(6)+'   '+note;
}
function latAvg(k){ return LAT[k]?.avg??null; }
function latLast(k){ return LAT[k]?.last??null; }
function latN(k){ return LAT[k]?.n||0; }
function wStats(key,all){ return WLAT[key]?.[all?'all':'recent']; }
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
  const any=['w_wall','w_cap'].some(k=>WLAT[k]&&WLAT[k].all?.n);
  let out='per word'.padEnd(15)+'p50'.padStart(7)+'p90'.padStart(7)+'avg'.padStart(7)
         +'  |'+'p50'.padStart(7)+'p90'.padStart(7)+'avg'.padStart(7)+'  (last 2 min | since clear)\n';
  if(!any) return out+'  waiting for a caption with timed words';
  out+=row('Mic → wall','w_wall',inkReceiptAt?'':'   no projector window open on this machine')
     +row('Mic → ready','w_ready','   engine finished the caption')
     +row('Mic → caption','w_cap','   received by the listening browser')
     +row('  wall reveal','w_reveal','   caption → drawn (typewriter, line hold)');
  const shown=WLAT.w_wall?WLAT.w_wall.all?.n:0;
  if(inkNotShown) out+='not shown'.padEnd(15)+String(inkNotShown).padStart(7)+' words ('
                      +Math.round(100*inkNotShown/(inkNotShown+shown))+'%)   captioned but never drawn\n';
  return out.replace(/\n$/,'');
}
