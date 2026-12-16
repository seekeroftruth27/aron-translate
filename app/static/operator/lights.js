// The header's lights and the names beside them: Soniox, the translator, the voice, the
// Router and the projectors; and the cache light.
import {$, cacheDot, deviceSel, modelSel, routerBox, streamDot, ttsBox, ttsProv} from './dom.js';
import {log} from './diag.js';
import {LAT_WINDOW, renderStageLat, routerSlow, scheduleLatRender} from './latency.js';
import {caps} from './caps.js';
import {allHeard, several} from './languages.js';
import {micDeaf, modeByDetector, renderHearChip, translatingNow} from './mic.js';
import {canHear} from './settings.js';
import {listening} from './listen.js';
import {yamState} from './sensors.js';
import {jEvent, optText} from './record.js';
import {webPublishing} from './outputs.js';
import {TTS_CHOICES} from './voice.js';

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
// The prompt-cache light. `c` is the server's per-call cache block (null when
// the call reported no usage) -- see _cache_state in app/server.py. All four
// backends report it now. The tooltip carries the token counts because the dot
// alone can't distinguish "cached 4202 tokens" from "cached 40", and what a
// miss MEANS differs by provider: Claude's cache is explicit and a miss is a
// prompt under the model's minimum, permanently, until the prompt is trimmed;
// OpenAI's and xAI's are automatic, and a miss is the normal first call of a
// session or a few minutes' idle -- only a RUN of misses says something is
// wrong (a prefix that changes per call).
function cacheProvider(model){
  model=model||'';
  return model.startsWith('gpt-') ? 'openai' : model.startsWith('grok-') ? 'xai'
       : model.startsWith('gemini-') ? 'gemini' : 'claude';
}
let _cachePrevOff=false;
export function setCacheLight(c,model){
  noteCache(c);
  if(!c){ setDot(cacheDot,'cache','Prompt cache: this call reported no usage'); _cachePrevOff=false; return; }
  const prov=cacheProvider(model);
  const offWhy={
    claude:'the cached prefix (translation_prompt.txt + glossary.tsv) is under this '
          +'model’s minimum, so the cache_control marker is silently ignored and every '
          +'call pays full input price. Haiku 4.5 needs 4096 tokens (Sonnet 5: 1024); it '
          +'cleared that by ~100 tokens on 2026-08-30 and has been trimmed under since. '
          +'Grow the glossary with earned entries (validation/scripts/idiom_mining.py) or pick Sonnet.',
    openai:'OpenAI caches prompts of 1024+ tokens automatically, so a miss is normal on the '
          +'first call of a session and after ~5–10 minutes idle. A run of misses means '
          +'the prompt prefix is changing from call to call.',
    xai:   'xAI caches by prefix (plus the conv-id header the app sends), so a miss is '
          +'normal on the first call of a session. A run of misses means the prefix is '
          +'changing from call to call.',
    gemini:'the explicit cache is disabled (CT_GEMINI_CACHE=0), still being built, or the '
          +'prompt is under Gemini’s 1024-token minimum. See the [gemini] console lines.'
  }[prov];
  const t={
    hit:  'Prompt cache HIT — '+c.read+' of '+c.prompt+' prompt tokens served from cache'
          +(prov==='claude'?' at ~0.1× input price':''),
    write:'Prompt cache WRITE — '+c.write+' tokens cached now at ~1.25×; expected on the '
          +'first call, after a 5-minute gap, or after editing the prompt or glossary',
    off:  'Prompt cache MISS — '+c.prompt+' prompt tokens at full price: '+offWhy
  }[c.state];
  setDot(cacheDot,'cache '+c.state,t);
  // Claude: any miss is a configuration fault, say so at once. Automatic caches:
  // the first miss is expected, the second in a row is not.
  if(c.state==='off' && (prov==='claude' || _cachePrevOff))
    log('warn','Prompt cache miss ('+c.prompt+' prompt tokens at full price'
        +(prov==='claude'?', uncached':', second in a row')+')');
  _cachePrevOff=(c.state==='off');
}
// Prompt-cache outcomes, one per translation call, kept alongside the latency
// rows. A miss is a cost the latency numbers never show, and the light on the
// Translation header only ever shows the LAST call -- the row gives the rate
// over the same window the averages use, which is what says whether caching
// is working this service or merely worked once.
export const CACHE={win:[],n:0,last:null};
function noteCache(c){
  CACHE.n++; CACHE.last=c;
  CACHE.win.push(c?c.state:null); if(CACHE.win.length>LAT_WINDOW) CACHE.win.shift();
  scheduleLatRender();
}
export function cacheRow(){
  if(!CACHE.n) return 'Prompt cache'.padEnd(15)+'—'.padStart(7)+'—'.padStart(9)
                     +''.padEnd(6)+'   no translation yet';
  const c=CACHE.last;
  const known=CACHE.win.filter(Boolean);              // calls that reported usage
  const hits=known.filter(st=>st==='hit').length;
  const rate=known.length ? Math.round(100*hits/known.length)+'% hit' : '—';
  const note=!c ? '   not reported by this call'
    : c.state==='hit'   ? '   '+c.read+' of '+c.prompt+' prompt tokens from cache'
    : c.state==='write' ? '   '+c.write+' tokens written; the next call should hit'
    :                     '   '+c.prompt+' prompt tokens at full price';
  return 'Prompt cache'.padEnd(15)+(c?c.state:'—').padStart(7)+rate.padStart(9)
        +('  x'+CACHE.n).padEnd(6)+note;
}
// ---- model names and health, for the header's lights ------------------------
// Escapes for both text and ATTRIBUTE positions (hence the quotes) -- shared by
// the HTML transcript export and the model-health chips below.
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,
  c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Provider · model id, the id spelled as the API spells it (one name for a
// model everywhere: picker, chip, log, console, pins, validation tables).
function mtProvider(v){
  return v.startsWith('gpt-') ? 'OpenAI' : v.startsWith('grok-') ? 'xAI'
       : v.startsWith('gemini-') ? 'Google' : 'Anthropic';
}
export function nativeMode(){ return modelSel.value==='none' || modelSel.value==='none-fast'; }   // Soniox's translation is the caption; no LLM
function nvFast(){ return modelSel.value==='none-fast'; }   // …one final segment at a time, nothing tentative shown
// Router (STT panel): Soniox's translation is the caption as under none, fast,
// but each segment is checked first (gpt-6-luna's decision API) and a doubtful
// one goes to the translator chosen in Model. Off under none, fast.
// With three languages or more, under none, fast and the Router alike, each language Soniox
// writes has a stream of its own (aron/pipeline/sxlane.py); under the Router, one it does not
// write keeps its translator.
export function routerOn(){ return !!(routerBox && routerBox.checked && caps.router) && !nativeMode() && (several() || allHeard()); }
// Soniox writes the captions (none, fast and the Router). Each caption goes by the language its
// words were in, so the source follows the speaker by itself, and Swap and Auto would only move the
// labels (the server's Pipeline.soniox_writes).
export function sonioxWrites(){ return nativeMode() || routerOn(); }
// ...and every one of them: no language ticked is left to the Model. Then no caption is cut by the
// Pace, which rests (listen.js pace, settings.js syncCutLock).
export function sonioxWritesAll(){ return sonioxWrites() && allHeard(); }
// ...and this page's stream's own segments make them. Not with three languages or more: each has a
// stream of its own, and this one is cut into the rows (caption_mode).
export function sxCaption(){ return sonioxWrites() && !several(); }
function mtChipLabel(){
  if(nvFast()) return 'Soniox · live translation, final segments (no LLM)'+(several()?', a stream for each language':'');
  if(nativeMode()) return 'Soniox · live translation (no LLM)';
  return mtProvider(modelSel.value)+' · '+modelSel.value+(canHear()?' + audio':'')+' (cloud)';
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
export function voiceLabel(){ return TTS_CHOICES[ttsProv.value]||'Voice'; }
function routerTip(){
  return !caps.router ? 'Decision Router: needs an OpenAI key'
       : routerOn() ? 'Decision Router: '+(caps.router_model||'gpt-6-luna')+' checks each line'
                      +(several()?', a Soniox stream for each language':'')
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
  const web=webPublishing(), w=pipe.web;
  $('lpWeb').classList.toggle('hide',!web);
  if(web) setDot($('webDot'),!w?'':w.ok?'live':'error',
    !w?'Nothing sent yet':w.ok?'Reaching your site':'Failing: '+w.err);
}
// The server's push watchdog (server.py "Push watchdog") sees both ends: the words
// Soniox finalized and the captions the projector store received. When speech kept
// arriving with nothing stored for CT_PUSH_WATCH_S seconds it lists an episode; the
// page copies each into its log and the session record, and again when it closes.
const watchLogged={};   // episode n -> 'open' | 'closed'
function noteWatch(w){
  if(!w||!Array.isArray(w.episodes)) return;
  for(const e of w.episodes){
    const done=e.recovered!==null&&e.recovered!==undefined;
    const st=done?'closed':'open';
    if(watchLogged[e.n]===st||(watchLogged[e.n]==='closed')) continue;
    const first=!watchLogged[e.n];
    watchLogged[e.n]=st;
    const pp=e.projectors+' projector page'+(e.projectors===1?'':'s')+' polling';
    if(first && !done)
      log('warn','push watchdog: '+e.words+' words spoken and no caption stored for '+Math.round(e.secs)+' s ('+pp+')');
    if(done)
      log(e.recovered?'info':'warn','push watchdog: '+(e.recovered?'captions stored again':'the speech stream closed')+' after '+Math.round(e.secs)+' s ('+e.words+' words waiting, '+pp+')');
    if(done||first) jEvent('push_gap',{from:e.at,secs:e.secs,words:e.words,projectors:e.projectors,recovered:done?!!e.recovered:null});
  }
}
export function takePipe(p){ pipe=p; noteWatch(pipe.watch); renderLights(); }
