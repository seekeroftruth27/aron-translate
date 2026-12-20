import {plan} from './settings.js';
// The header's lights and the names beside them: Soniox, the translator, the voice, the
// Router and the projectors; and the cache light.
import {$, cacheDot, deviceSel, modelSel, streamDot, ttsBox, ttsProv} from './dom.js';
import {renderStageLat, routerSlow} from './latency.js';
import {caps} from './caps.js';
import {several} from './languages.js';
import {micDeaf, modeByDetector, renderHearChip, translatingNow} from './mic.js';
import {listening} from './listen.js';
import {yamState} from './sensors.js';
import {optText} from './record.js';
import {webOn} from './lanes.js';

export function setDot(el,state,title){
  el.className='dot'+(state?' '+state:'');
  el.title=title||'';
  const pill=el.closest('.pill'); if(pill) refreshPillTip(pill);
}
// A light's tooltip: what the link is (data-base), each of its dots' states, and
// the stage's averages (data-stat, from renderStageLat).
function refreshPillTip(pill){
  const states=[...pill.querySelectorAll('.dot')].filter(d=>!d.classList.contains('hide')).map(d=>d.title);
  pill.title=[pill.dataset.base,...states,pill.dataset.stat].filter(Boolean).join('\n');
}
export function setTip(id,stat){ const el=$(id); if(!el) return; el.dataset.stat=stat||''; refreshPillTip(el); }
export function setStreamLight(state,title){ setDot(streamDot,state,title); }
// The same cache sample is shown in every tab, including after a reconnect.
export function setCacheLight(sample){
  const c=sample?.last;
  if(!c) return setDot(cacheDot,'cache',sample?.n?'No usage reported for this call':'No translation yet');
  const note=c.state==='hit' ? c.read+' of '+c.prompt+' prompt tokens from cache'
    : c.state==='write' ? c.write+' tokens written to cache'
    : c.prompt+' prompt tokens at full price';
  setDot(cacheDot,'cache '+c.state,sample.model+' · '+note+(sample.hint?'\n'+sample.hint:''));
}
// ---- model names and health, for the header's lights ------------------------
// Escapes for both text and ATTRIBUTE positions (hence the quotes) -- shared by
// the HTML transcript export and the model-health chips below.
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,
  c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Provider · model id, the id spelled as the API spells it (one name for a
// model everywhere: picker, chip, log, console, pins, validation tables).
export function nativeMode(){ return !!plan.native; }
export function routerOn(){ return !!plan.router; }
export function sonioxWritesAll(){ return plan.all_native ?? nativeMode(); }
function mtChipLabel(){
  if(nativeMode()) return 'Soniox · live translation, final segments (no LLM)'+(several()?', a stream for each language':'');
  const model=modelSel.selectedOptions[0];
  return model ? model.dataset.provider+' · '+model.value+(plan.hears_audio?' + audio':'')+' (cloud)' : '';
}
// A pinned model that has drifted, or one running far slower than its baseline,
// is worth surfacing where the operator already looks to see what is running --
// beside the model chip itself, rather than buried in the server console.
function healthChips(){
  let out='';
  for(const p of (caps.model_pins||[]))
    out+='<span class="pill warn" role="listitem" title="'+esc(p.detail||'')
        +'">⚠ '+esc(p.model)+' '+esc(p.status)+'</span>';
  for(const s of (caps.model_slow||[]))
    out+='<span class="pill warn" role="listitem" title="Median '+s.p50+'s vs the '+s.baseline
        +'s it was pinned at — check it has not been silently remapped.">⚠ '
        +esc(s.model)+' slow</span>';
  return out;
}
// ---- the lights ------------------------------------------------------------
// One per link in the pipe, in the header. The stage lights (streamDot, mtDot,
// cacheDot, ttsDot) are set where their stage acts; these name each link and set
// the ones that follow configuration or the server: Mic, the Decision Router,
// the projector and the web relay.
let pipe={projectors:0,web:null};   // the outputs, as the server last said (status.outputs)
export function voiceLabel(){ return ttsProv.selectedOptions[0]?.textContent||'Voice'; }
function routerTip(){
  return !caps.router ? 'Decision Router: needs an OpenAI key'
       : routerOn() ? 'Decision Router: '+(caps.router_model||'gpt-6-luna')+' checks each line'
                      +(several()?', one Soniox stream per supported target':'')
       : 'Decision Router is off';
}
export function renderRouterLight(){
  $('lpRouter').classList.toggle('off',!routerOn());
  setDot($('routerDot'),routerOn()&&listening?(routerSlow()?'held':'live'):'',routerTip());
}
export function renderStageModels(){
  $('routerName').textContent=caps.router_model||'gpt-6-luna';
  $('mtName').textContent=nativeMode()?'none, fast':modelSel.value;
  $('lpMt').dataset.base='Translator: '+mtChipLabel();
  cacheDot.classList.toggle('hide',nativeMode());
  // A pinned model that has drifted, or one running far slower than its
  // baseline, lights up beside the translator's own light.
  $('mtHealth').innerHTML=healthChips();
  $('lpTts').classList.toggle('hide',!caps.tts);
  $('lpTts').classList.toggle('off',!ttsBox.checked);
  $('lpTts').dataset.base='Voice: '+voiceLabel();
  $('ttsName').textContent=voiceLabel();
  renderLights();
  renderStageLat();
}
// Mic: listening, muted, or not. Projector: any projector page polling the
// caption store, on any machine. Web: shown only while Web captions is on, lit
// by how the server's last relay to the site went.
export function renderLights(){
  renderHearChip();
  const held=!translatingNow(), deaf=micDeaf();
  setDot($('micDot'),!listening?'':deaf?'fallback':held?'held':'live',
    (!listening?'Not listening':held?(modeByDetector==='prayer'?'Muted for prayer by Gate prayer':modeByDetector?'Muted for music by Gate music':'Muted'):'Hearing '+(optText(deviceSel)||'the default device'))
    +'\nMusic detector: '+(yamState==='ready'?'ready':yamState==='error'?'unavailable':'loading')+(deaf?'\n'+deaf:''));
  const n=pipe.projectors||0;
  $('lpProj').classList.toggle('off',!n);
  setDot($('projDot'),n?'live':'',n?n+' projector page'+(n===1?'':'s')+' open':'No projector page is open');
  const web=webOn(), w=pipe.web;
  $('lpWeb').classList.toggle('hide',!web);
  if(web) setDot($('webDot'),!w?'':w.ok?'live':'error',
    !w?'Nothing sent yet':w.ok?'Reaching your site':'Failing: '+w.err);
}
export function takePipe(p){ pipe=p; renderLights(); }
