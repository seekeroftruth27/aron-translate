// The event log and the Diagnostics panel (the Debug button): what this page and the server
// said, the server's status, the voice's credits, and the network check.
import {debugBtn, diagClearLog, diagCopy, diagEl, diagLat, diagLog, diagNet, diagNetOut, diagRefresh,
        diagStatus, diagUsage} from './dom.js';
import {renderLatency} from './latency.js';
import {mdRenderDiag, pgRenderDiag} from './sensors.js';
import {J} from './record.js';

// ---- diagnostics: ring-buffer event log + server status snapshot ----------
const LOG=[], LOG_MAX=300;
export let diagOpen=false;
const J_LOG_MAX=10000;
export function log(level,msg,local=true){
  const e={t:new Date().toLocaleTimeString(),level:level||'info',msg};
  LOG.push(e); if(LOG.length>LOG_MAX) LOG.shift();
  if(local){
    J.log.push({at:Date.now(),level:e.level,msg}); if(J.log.length>J_LOG_MAX) J.log.shift();
    J.dirty=true;
  }
  if(diagOpen) appendLogLine(e);
}
function appendLogLine(e){
  const d=document.createElement('div');
  d.className='dl'+(e.level&&e.level!=='info'?' '+e.level:'');
  const ts=document.createElement('span'); ts.className='t'; ts.textContent=e.t+'  ';
  d.appendChild(ts); d.appendChild(document.createTextNode(e.msg));
  diagLog.appendChild(d); diagLog.scrollTop=diagLog.scrollHeight;
}
function renderLog(){ diagLog.textContent=''; LOG.forEach(appendLogLine); }
async function refreshStatus(){
  let s; try{ s=await (await fetch('/status')).json(); }
  catch(e){ diagStatus.textContent='status unavailable: '+e.message; return; }
  const yn=v=>v?'✓':'✗';
  let out=
    'STT (Soniox)  '+yn(s.stt)+'\n'+
    'TTS           '+yn(s.tts)+'\n'+
    'uptime '+s.uptime_s+'s';
  if(s.keys){   // per-key health (server: non-ASCII / missing key detection)
    const kl=(label,k)=>{
      if(!k||!k.present) return '\n'+label+'✗ not set';
      if(k.ok) return '\n'+label+'✓';
      // problem is a long sentence; show just its first clause on this line
      return '\n'+label+'⚠ '+(k.problem?k.problem.split(' -- ')[0]:'invalid');
    };
    out+='\n'+
      kl('key Anthropic  ',s.keys.anthropic)+
      kl('key Soniox     ',s.keys.soniox)+
      kl('key ElevenLabs ',s.keys.elevenlabs);
  }
  diagStatus.textContent=out;
}
const _nf=n=>(n==null?'?':Number(n).toLocaleString());
async function fetchUsage(){
  let u; try{ u=await (await fetch('/usage')).json(); }
  catch(e){ diagUsage.textContent='usage unavailable: '+e.message; return; }
  renderUsage(u);
}
let usageEl=null;            // ElevenLabs' credits, as last fetched
export function renderUsage(u){
  if(u.elevenlabs!==undefined) usageEl=u.elevenlabs;
  const s=u.session||{}, el=usageEl;
  let elline;
  if(el&&el.limit!=null) elline='EL credits  '+_nf(el.used)+' / '+_nf(el.limit)+' used  ('+_nf(el.limit-el.used)+' left)';
  else if(el&&el.error) elline='EL credits  ('+el.error+')';
  else elline='EL credits  (unavailable)';
  diagUsage.textContent=elline+'\n'+
    'this run    STT '+(s.stt_min||0)+' min · TTS '+_nf(s.tts_chars||0)+' chars · MT '+(s.claude_calls||0)+' calls';
}
function toggleDebug(){
  diagOpen=!diagOpen; diagEl.hidden=!diagOpen; debugBtn.classList.toggle('on',diagOpen);
  debugBtn.setAttribute('aria-pressed',diagOpen?'true':'false');
  if(diagOpen){ renderLog(); refreshStatus(); fetchUsage(); mdRenderDiag(); pgRenderDiag(); renderLatency(); }
}
function copyDiag(){
  const text=diagStatus.textContent+'\n\n'+diagLat.textContent
            +'\n\n'+LOG.map(e=>e.t+' ['+e.level+'] '+e.msg).join('\n');
  navigator.clipboard.writeText(text).then(
    ()=>log('ok','diagnostics copied to clipboard'),
    ()=>log('warn','clipboard copy blocked by browser'));
}
debugBtn.addEventListener('click',toggleDebug);

diagRefresh.addEventListener('click',()=>{ refreshStatus(); fetchUsage(); });
diagCopy.addEventListener('click',copyDiag);
diagClearLog.addEventListener('click',()=>{ LOG.length=0; diagLog.textContent=''; });
// Transport check: the in-app net_diag. On click only -- it hits the network
// (its own test connections), never the live caption path, so run it in a lull.
if(diagNet) diagNet.addEventListener('click',async ()=>{
  diagNet.disabled=true; diagNetOut.textContent='checking transport…';
  try{ renderNetDiag(await fetch('/netdiag',{cache:'no-store'}).then(r=>r.json())); }
  catch(e){ diagNetOut.textContent='network check failed'; }
  finally{ diagNet.disabled=false; }
});
function renderNetDiag(d){
  if(!d||!d.hosts||!d.hosts.length){ diagNetOut.textContent='no hosts to check'; return; }
  const floor=h=> (h.dns||0)+((h.tcp&&h.tcp.avg)||0)+((h.tls&&h.tls.avg)||0);
  const max=Math.max(1,...d.hosts.map(floor));
  const MAXPX=240;
  const seg=(ms,c)=> ms>0 ? '<span class="nseg" style="width:'+Math.max(1,Math.round(ms/max*MAXPX))+'px;background:'+c+'"></span>' : '';
  diagNetOut.innerHTML = d.hosts.map(h=>{
    if(h.error) return '<div class="lcrow"><span class="lclabel">'+h.label+'</span>'
      +'<span class="lcval" style="color:var(--danger-text)">'+h.error+' failed</span></div>';
    const dns=h.dns||0, tcp=(h.tcp&&h.tcp.avg)||0, tls=(h.tls&&h.tls.avg)||0;
    const jit=h.tcp&&h.tcp.jit, note=[h.loss?h.loss+' lost':'', (jit>=3)?'jitter '+jit+'ms':''].filter(Boolean).join(' · ');
    return '<div class="lcrow"><span class="lclabel">'+h.label+'</span>'
      +'<span class="nbar">'+seg(dns,'var(--text-2)')+seg(tcp,'var(--accent-text)')+seg(tls,'var(--gold)')+'</span>'
      +'<span class="lcval">'+Math.round(floor(h))+' ms</span>'
      +(note?'<span class="lcval" style="color:var(--warn)">'+note+'</span>':'')
      +'</div>';
  }).join('')
    +'<div class="lcnote"><span style="color:var(--text-2)">█</span> DNS &nbsp;'
    +'<span style="color:var(--accent-text)">█</span> TCP (round trip = RTT) &nbsp;'
    +'<span style="color:var(--gold)">█</span> TLS &nbsp;— transport floor before any provider byte · on-demand</div>';
}
