// The operator's settings. The server keeps them (aron/settings.py), and its copy counts; this
// browser keeps one for the first paint. The drawer, the knobs and the extra ears.
import {$, autoModeBox, autoPrayerBox, cloneAccent, cloneCapture, cloneDel, cloneStrength, cloneTest,
        delayEl, deviceSel, earsBox, elVoice, exprTags, gainEl, gainV, langBtn, modelSel, musicGateSel, paceEl, paceV,
        ppStream, routerBox, speedEl, speedV, steadyBox, sxModelSel, sxVoice, ttsBox, ttsOutSel, ttsProv,
        voiceFit, voiceprintMatch} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderLatency, renderStageLat} from './latency.js';
import {nativeMode, renderStageModels, routerOn, sonioxWritesAll, voiceLabel} from './lights.js';
import {attendant, savedAttendant} from './attendant.js';
import {caps, LANG_NAMES} from './caps.js';
import {allHeard, autoFlip, buildLangMenu, fitLangsToModel, heardLang, langs, savedAutoFlip, setAutoFlip, setLangs, several} from './languages.js';
import {autoMode, autoPrayer, savedGates} from './mic.js';
import {engineTell, pace, paceName} from './listen.js';
import {optText} from './record.js';
import {recAutoBox, recBox} from './recording.js';
import {renderLinesSeg, wallBands, wallBandsN, wallDwell, wallHighlight, wallLines, wallWps} from './outputs.js';
import {cloneMsg, deleteCapturedVoice, reflectCloneButtons, reflectTtsProvider, startVoiceCapture,
        reflectFit, testCapturedVoice, TTS_CHOICES, ttsProvider} from './voice.js';
import {rerouteAudioOut, STYLED_MIN_S, voiceDelayS, voiceStyled} from './player.js';
import {savedLanes, takeLanes, webSpeech, webText} from './lanes.js';

export let earLabels={};         // ear name -> label, from /caps
let earsWanted=[];        // the ticked ears (saved; applied when available)
// How long a likely mis-hear waits for the ears: the server's CT_EAR_WAIT_MS
// (default 0.7 s; longer gained nothing, validation/results/2026-10-10-ear-done).
// The page's slider was removed 2026-10-28.
export function earWaitMs(){ return Math.max(0, Math.min(1500, +caps.ear_wait_ms||0)); }
export function selectedEars(){ return [...earsBox.querySelectorAll('input:checked')].map(i=>i.value); }
// The translator hears each caption's own audio beside Soniox's text whenever it is
// this model -- the only one measured to do it (translate_gemini.py GEMINI_MODELS);
// its menu entry says so ("+ audio"). There is no separate switch.
export const HEAR_MODEL='gemini-3.6-flash';
export function canHear(){ return modelSel.value===HEAR_MODEL; }
export function hearOn(){ return canHear(); }
// The extra ears (STT panel), offered unless the server has CT_EARS=0 (then /caps
// lists none, none of their controls show and none of their state is used or
// sent, but what the operator last chose is kept). A ticked ear's reading of a
// row always goes to the translator when it is there and differs from Soniox's
// -- there is no separate switch. "Translator hears the caption" is not an ear.
export function earsEnabled(){ return (caps.ears||[]).length>0; }
export function renderEars(){
  earsBox.textContent='';
  for(const e of (caps.ears||[])){
    earLabels[e.name]=e.label;
    const l=document.createElement('label');
    l.title=e.label+' listens beside Soniox; its reading shows under each row.';
    const i=document.createElement('input'); i.type='checkbox'; i.value=e.name; i.checked=earsWanted.includes(e.name);
    i.addEventListener('change',()=>{ earsWanted=selectedEars(); onEarsChanged(); });
    l.append(i,' '+e.label); earsBox.appendChild(l);
  }
}
export function syncEarsUI(){
  $('earsRow').classList.toggle('hide',!earsEnabled());
}
function onEarsChanged(){
  saveSettings();
  log('info','ears: '+(selectedEars().map(n=>earLabels[n]||n).join(', ')||'none'));
}
// The Settings drawer. Settings are chosen before a service and left alone
// during one, so they slide over the page from the left instead of taking room
// on it. The Settings button at the end of the ribbon opens it, and so does
// each readout under the ribbon, at its section;
// Esc, the close button or a click outside closes it.
const setDrawer=$('settings'), setScrim=$('scrim');
const setBtns=[$('setBtn')];
function setSettingsOpen(open,sec){
  setDrawer.hidden=!open; setScrim.hidden=!open;
  for(const b of setBtns) b.setAttribute('aria-expanded',open?'true':'false');
  if(open){
    const at=sec && $('sec-'+sec);
    if(at) at.scrollIntoView({block:'start'}); else setDrawer.scrollTop=0;
    $('setClose').focus({preventScroll:true});
  }
  // Hand focus back to the page: the shortcuts ignore a focused control.
  else if(setDrawer.contains(document.activeElement)) document.activeElement.blur();
}
for(const b of setBtns) b.addEventListener('click',()=>setSettingsOpen(setDrawer.hidden));
$('setClose').addEventListener('click',()=>setSettingsOpen(false));
setScrim.addEventListener('click',()=>setSettingsOpen(false));
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !setDrawer.hidden) setSettingsOpen(false); });
for(const b of document.querySelectorAll('.info[data-sec]'))
  b.addEventListener('click',()=>setSettingsOpen(true,b.dataset.sec));
// Under the Router (and none, fast) the captions follow Soniox's own translation
// segments, so the Pace bar is greyed out: not while the Model writes one of them, a
// language Soniox does not.
// Pace's only reach there would be Soniox's endpoint delay, and Soniox's
// segments do not follow it: 1300 vs 2200 ms cut 193 of ~198 packets at the same
// word, sealed 0.59 s after it either way (2026-10-09, validation/results/2026-10-09-ear-sermon).
export function syncCutLock(){
  paceEl.disabled=sonioxWritesAll();
  renderPaceSeg();
}

// ---- persisted settings ---------------------------------------------------
export function saveSettings(){
  const s=readSettings();
  try{ localStorage.setItem('ct_settings',JSON.stringify(s)); }catch{}
  pushSettings();
}
function readSettings(){
  return {gain:gainEl.value,pace:paceEl.value,paceV:2,
           wallWps:wallWps.value,wallDwell:wallDwell.value,wallHighlight:wallHighlight.value,
           wallLines:wallLines.value,wallBands:wallBands.value,
           device:deviceSel.value,sxModel:sxModelSel.value||sxModelSel.dataset.want||"",tts:ttsBox.checked,
           langs:langs.join(','),autoFlip,
           // autoMode (may a detector move the badge?) persists; serviceMode
           // itself deliberately does not -- see setServiceMode.
           autoMode,musicGate:musicGateSel.value,autoPrayer,attendant,
           model:modelSel.value,
           speed:speedEl.value,voiceDelay:delayEl.dataset.saved?delayEl.value:null,
           elVoice:elVoice.value,ttsOut:ttsOutSel.value,
           ears:earsWanted,
           ttsProv:ttsProv.value,sxVoice:sxVoice.value,exprTags:exprTags.checked,voiceSteady:steadyBox.checked,
           voiceFit:voiceFit.value,voiceprintMatch:!!(voiceprintMatch&&voiceprintMatch.checked),
           cloneAccent:cloneAccent.checked,cloneStrength:cloneStrength.value,
           rec:recBox.checked,recAuto:recAutoBox.checked,
           webText:webText.slice(),webSpeech:webSpeech.slice()};
}
// ---- the server's copy of the settings (aron/settings.py) -----------------------
// The server's copy counts. This page sends what its operator changed, and nothing
// else: a menu still filling in, or a value this browser cannot offer, is not a
// change. localStorage keeps a copy for the first paint.
export let setSrv={}, setBase={}, setTodo={}, setApplying=false, setReady=false;
const setSame=(a,b)=>a===b || (a!=null && b!=null && (Array.isArray(a)||Array.isArray(b) ? JSON.stringify(a)===JSON.stringify(b) : String(a)===String(b))) || (a==null && b==null);
function allSettings(){
  const s=readSettings(); delete s.paceV;
  const flag=k=>localStorage.getItem(k)==='1';
  return {...s, router:flag('ct_router'), ppstream:flag('ct_ppstream')};
}
// The controls have settled (menus filled): from here a difference is the operator's.
// A menu filled late (voices, devices): what it shows now is not a change either.
export function settingsFilled(...keys){ if(!setReady) return; const s=allSettings(); for(const k of keys) setBase[k]=s[k]; }
export function settingsSettled(){ setBase=allSettings(); setReady=true; sendSettings(); }
function sendSettings(){
  if(!setReady || setApplying) return;
  const now=allSettings();
  for(const k of Object.keys(now)) if(!setSame(now[k],setBase[k])) setTodo[k]=now[k];
  setBase=now;
  for(const k of Object.keys(setTodo)) if(k in setSrv && setSame(setTodo[k],setSrv[k])) delete setTodo[k];
  if(!chan.live || !Object.keys(setTodo).length) return;       // it goes when the link is back
  const changes=setTodo; setTodo={};
  for(const k of Object.keys(changes)) if(changes[k]===undefined) delete changes[k];
  chan.cmd('settings.set',{changes}).then(
    ()=>{ setSrv={...setSrv,...changes}; },
    e=>{
      if(e.message==='no answer'){ setTodo={...changes,...setTodo}; setTimeout(sendSettings,1000); return; }
      log('warn','setting refused: '+e.message);
      const back={}; for(const k of Object.keys(changes)) if(k in setSrv) back[k]=setSrv[k];
      applySettings(back);
    });
}
// A change made elsewhere (another window, the server): move the control as a hand
// would, so everything that follows from it does. Nothing it moves is sent back.
function applySettings(ch){
  const tick=(el,v)=>{ if(el.checked!==!!v){ el.checked=!!v; el.dispatchEvent(new Event('change')); } };
  const put=(el,v,ev)=>{ if(String(el.value)===String(v)) return; const was=el.value; el.value=v;
    if(String(el.value)!==String(v)){ el.value=was; return; }        // not offered here
    el.dispatchEvent(new Event(ev||'change')); };
  const APPLY={
    gain:v=>put(gainEl,v,'input'), pace:v=>put(paceEl,v,'input'), speed:v=>put(speedEl,v,'input'),
    voiceDelay:v=>{ if(v==null){ delete delayEl.dataset.saved; reflectKnobs(); } else put(delayEl,v,'input'); },
    wallWps:v=>put(wallWps,v), wallDwell:v=>put(wallDwell,v), wallHighlight:v=>put(wallHighlight,v), wallLines:v=>put(wallLines,v),
    wallBands:v=>put(wallBands,v),
    model:v=>put(modelSel,v),         // before the languages: it says which can be ticked
    langs:v=>{ if(langs.join(',')!==v) setLangs(v.split(',')); }, autoFlip:v=>{ if(autoFlip!==v) setAutoFlip(v); },
    router:v=>{ if(!routerBox.disabled) tick(routerBox,v); },
    autoMode:v=>tick(autoModeBox,v), musicGate:v=>put(musicGateSel,v), autoPrayer:v=>tick(autoPrayerBox,v), attendant:v=>tick($('attendant'),v),
    ppstream:v=>{ if(ppStream) tick(ppStream,v); },
    webstream:v=>{},              // the one Web switch, before each language had its own: the server migrates it
    webText:v=>takeLanes('webText',v), webSpeech:v=>takeLanes('webSpeech',v),
    tts:v=>tick(ttsBox,v), ttsProv:v=>put(ttsProv,v), sxVoice:v=>put(sxVoice,v), elVoice:v=>put(elVoice,v),
    exprTags:v=>tick(exprTags,v), voiceSteady:v=>tick(steadyBox,v), ttsOut:v=>put(ttsOutSel,v), device:v=>put(deviceSel,v),
    voiceFit:v=>put(voiceFit,v), voiceprintMatch:v=>{ if(voiceprintMatch) tick(voiceprintMatch,v); },
    sxModel:v=>put(sxModelSel,v),
    cloneAccent:v=>tick(cloneAccent,v), cloneStrength:v=>put(cloneStrength,v),
    rec:v=>tick(recBox,v), recAuto:v=>tick(recAutoBox,v),
    ears:v=>{ if(!setSame(v,earsWanted)){ earsWanted=v; renderEars(); onEarsChanged(); } },
  };
  setApplying=true;
  try{ for(const k of Object.keys(APPLY)) if(k in ch){ try{ APPLY[k](ch[k]); }catch(e){ log('warn','setting '+k+': '+e.message); } } }
  finally{ setApplying=false; }
  setBase=allSettings();
  try{ localStorage.setItem('ct_settings',JSON.stringify(readSettings())); }catch{}
}
chan.on('settings.changed',d=>{
  setSrv={...setSrv,...d.changes};
  if(!setReady || d.by===chan.client) return;
  const ch={...d.changes}; for(const k of Object.keys(setTodo)) delete ch[k];   // this operator's own, on its way
  applySettings(ch);
});
chan.on('snapshot:settings',d=>{
  const was=setSrv; setSrv={...d.values};
  if(!setReady) return;
  const ch={}; for(const k of Object.keys(setSrv)) if(!(k in setTodo) && !setSame(setSrv[k],was[k])) ch[k]=setSrv[k];
  applySettings(ch);
});
chan.on('welcome',()=>setTimeout(sendSettings,0));
// What the operator changed goes to the server, so a different browser, a private
// window or a cleared cache opens on it rather than on defaults; and the stream is told.
export function pushSettings(){ engineTell(); sendSettings(); }
export function loadSettings(){
  let s; try{ s=JSON.parse(localStorage.getItem('ct_settings')||'{}'); }catch{ s={}; }
  if(s.gain!=null)gainEl.value=s.gain;
  // Migration: `sent` held the old Sentence-pause slider in MILLISECONDS
  // (600-4000). Anything outside the 0-2 stop range is one of those, so map it
  // by the pause it asked for rather than clamping every old setting to Pronto.
  // paceV 2 (2026-10-10): the Soniox stop went in at 0, so an older saved
  // stop moves one to the right (Pronto 0 -> 1 ...).
  if(s.pace!=null) paceEl.value = s.paceV===2 ? s.pace : (+s.pace||0)+1;
  // The Soniox stop (0) left the menu 2026-10-29; it cut like Pronto.
  if(+paceEl.value<1) paceEl.value=1;
  else if(s.sent!=null){
    const ms=parseFloat(s.sent);
    paceEl.value = ms>=1800 ? 3 : ms<=900 ? 1 : 2;
  }
  if(s.tts!=null)ttsBox.checked=s.tts;
  if(s.wallWps!=null)wallWps.value=s.wallWps;
  if(s.wallDwell!=null){ wallDwell.value=s.wallDwell; wallDwell.dataset.saved='1'; }
  if(s.wallHighlight!=null){ wallHighlight.value=s.wallHighlight; wallHighlight.dataset.saved='1'; }
  // A saved choice the menus no longer offer (1/4/5 lines, 70/150%) falls back.
  if(s.wallLines!=null){ wallLines.value=s.wallLines; if(wallLines.value) wallLines.dataset.saved='1'; else wallLines.value='3'; }
  if(s.wallBands!=null){ wallBands.value=s.wallBands; if(!wallBands.value) wallBands.value='4'; }
  if(s.device!=null)deviceSel.dataset.want=s.device;
  if(s.sxModel)sxModelSel.dataset.want=s.sxModel;       // applied in loadCaps, once the choices exist
  // Stashed rather than applied: caps.target_languages doesn't exist until /caps
  // lands, so the tick list is validated and applied in buildLangMenus.
  if(s.langs)langBtn.dataset.want=s.langs;
  if(s.autoFlip!=null)savedAutoFlip(s.autoFlip);
  savedGates(s.autoMode,s.autoPrayer);
  if(s.musicGate==='loose'||s.musicGate==='tight') musicGateSel.value=s.musicGate;
  if(s.attendant!=null)savedAttendant(s.attendant);
  // Stashed rather than applied: the xAI options don't exist until /caps
  // lands, so a persisted Grok pick is re-applied in buildXaiOptions (same
  // dataset.want pattern the language menus use).
  if(s.model==='none') s.model='none-fast';   // "none" left the menu 2026-09-24: same lane, the fast form
  // Replaced 2026-10-01 by their faster successors: a saved pick keeps its intent.
  if(s.model==='claude-sonnet-5') s.model='claude-sonnet-5-5';
  if(s.model==='gpt-5.2') s.model='gpt-6-luna';
  // The first hearing build named it as a model; now it is the Ears row's switch.
  if(typeof s.model==='string' && s.model.endsWith('+hears')){ s.model=s.model.slice(0,-6); s.hear=true; }
  if(s.model){ modelSel.dataset.want=s.model; modelSel.value=s.model; }
  if(s.speed!=null)speedEl.value=s.speed;
  if(s.voiceDelay!=null){ delayEl.value=s.voiceDelay; delayEl.dataset.saved='1'; }
  if(s.elVoice!=null)elVoice.dataset.want=s.elVoice;
  if(Array.isArray(s.ears))earsWanted=s.ears;
  // the first build's single ElevenLabs switch
  if(s.ear2) earsWanted=['elevenlabs'];
  if(s.ttsOut!=null)ttsOutSel.dataset.want=s.ttsOut;
  if(s.exprTags!=null)exprTags.checked=!!s.exprTags;
  if(s.voiceSteady!=null)steadyBox.checked=!!s.voiceSteady;
  if(s.voiceFit!=null)voiceFit.value=s.voiceFit;
  if(s.voiceprintMatch!=null&&voiceprintMatch)voiceprintMatch.checked=!!s.voiceprintMatch;
  // Stashed rather than applied: whether clips are kept is the SERVER's state,
  // and /caps reports it -- these say what this operator last chose, and are
  // pushed back there only if they disagree (see loadCaps).
  if(s.rec!=null)recBox.dataset.want=s.rec?'1':'0';
  if(s.recAuto!=null)recAutoBox.dataset.want=s.recAuto?'1':'0';
  // Stashed, not applied: neither the provider list nor the Soniox voice roster
  // exists until /caps and /voices land, so both are re-applied there.
  // Before 2026-10-28 the service and the ElevenLabs model were two menus; a
  // saved older model becomes v4 Turbo.
  if(s.ttsProv==='elevenlabs') s.ttsProv=s.elModel==='eleven_v4'?'eleven_v4':'eleven_v4_turbo';
  if(s.ttsProv!=null)ttsProv.dataset.want=s.ttsProv;
  if(s.sxVoice!=null)sxVoice.dataset.want=s.sxVoice;
  if(s.cloneAccent!=null)cloneAccent.checked=s.cloneAccent;
  // Each language's website (its tag's settings); before, the one Web switch said for them all.
  savedLanes(s, localStorage.getItem('ct_webstream')==='1');
  if(s.cloneStrength)cloneStrength.value=s.cloneStrength;
  reflectKnobs();
  renderLinesSeg();
}
export function reflectKnobs(){
  gainV.textContent=(gainEl.value>0?'+':'')+gainEl.value+' dB';
  renderPaceSeg();
  speedV.textContent=(speedEl.value/100).toFixed(2)+'×';
  if(!delayEl.dataset.saved&&caps&&caps.voice_delay_s!=null) delayEl.value=Math.min(12,Math.max(6,caps.voice_delay_s));
  const wait=voiceDelayS();
  $('delayV').textContent=wait+' s';
  $('delayHelp').textContent=voiceStyled()&&+delayEl.value<STYLED_MIN_S
    ? 'Expression tags need about 2 s to style each clip, so the voice waits '+wait+' s.'
    : steadyBox.checked ? 'Each sentence starts '+wait+' s after his first word. 12 s rides out most long ones.'
    : 'Finished sentences are read at once. Longer: fewer cut at a comma.';
}
[gainEl,paceEl].forEach(el=>el.addEventListener('input',()=>{reflectKnobs();saveSettings();}));
[speedEl].forEach(el=>el.addEventListener('input',()=>{reflectKnobs();saveSettings();}));
delayEl.addEventListener('input',()=>{ delayEl.dataset.saved='1'; reflectKnobs(); saveSettings(); });
exprTags.addEventListener('change',reflectKnobs);
steadyBox.addEventListener('change',()=>{ reflectKnobs(); saveSettings(); });
voiceFit.addEventListener('change',()=>{ reflectFit(); saveSettings(); });
// Pace as three stops; the hidden #pace keeps the stop's index into PACE. The
// Soniox stop (0) left the menu 2026-10-29: the Decision Router follows Soniox's
// own segments anyway (see syncCutLock).
const PACE_HELP={Pronto:'About 3–7 words a caption. Reaches the wall soonest.',
                 Moderato:'About 7–10 words a caption. The default.',
                 Lento:'About 10–14 words a caption. Most context for the translator.'};
const paceSeg=$('paceSeg');
function renderPaceSeg(){
  const locked=paceEl.disabled;
  paceSeg.classList.toggle('locked',locked);
  for(const b of paceSeg.querySelectorAll('button')){
    b.setAttribute('aria-pressed',b.dataset.v===String(paceEl.value)?'true':'false');
    b.disabled=locked;
  }
  $('paceHelp').textContent=locked ? 'Not used with '+(nativeMode()?'none, fast':'the Decision Router')+': Soniox’s own segments set the captions.'
    : (routerOn()?'For '+modelOnly()+' only: Soniox’s own segments set the others. ':'')+(PACE_HELP[pace().name]||'');
  paceV.textContent=paceName();
}
for(const b of paceSeg.querySelectorAll('button')) b.addEventListener('click',()=>{
  if(paceEl.disabled || paceEl.value===b.dataset.v) return;
  paceEl.value=b.dataset.v;
  paceEl.dispatchEvent(new Event('input'));
});
// Speak, in the ribbon. The hidden #tts box is still what every reader checks;
// this button flips it and shows it.
const speakBtn=$('speakBtn');
export function reflectSpeak(){
  const on=ttsBox.checked;
  speakBtn.classList.toggle('hide',!caps.tts);
  speakBtn.setAttribute('aria-pressed',on?'true':'false');
  speakBtn.querySelector('.mt').textContent=on?'Speak on':'Speak off';
  speakBtn.title=on?'The translation is spoken aloud. Click to stop speaking.'
                   :'Speak the translation aloud (adds a little latency).';
  $('speakNote').classList.toggle('hide',on||!caps.tts);
  renderStrip(); renderStageModels();
}
speakBtn.addEventListener('click',()=>{
  ttsBox.checked=!ttsBox.checked;
  ttsBox.dispatchEvent(new Event('change'));
  speakBtn.blur();   // the shortcuts ignore a focused button (see the keydown handler)
});
ttsBox.addEventListener('change',reflectSpeak);
// The read-only strip under the ribbon: the input, then Voice and Wall as set.
export function renderStrip(){
  $('devName').textContent=$('devName').title=optText(deviceSel)||'Default device';   // a long name ends in …: whole here
  const o=(ttsProvider()==='soniox'?sxVoice:elVoice).selectedOptions[0];
  // The voice's own name only: ElevenLabs names its voices "George - Warm,
  // Captivating Storyteller" or "Bogdan, voce radio/tv", a captured voice is
  // "Guest speaker · 18 Oct 20:02", and the strip has room for the name (the whole
  // of it is in the tooltip). "Default" names the voice it speaks with (voice.js nameDefault).
  const full=!o ? '' : o.value ? o.textContent.replace(/^◉\s*/,'').trim() : (o.dataset.name||'');
  const who=full.split(/\s+[-–—·]\s+|,\s/)[0], on=ttsBox.checked&&caps.tts;
  $('voiceInfo').textContent=!on ? 'off' : (who?who+', ':'')+voiceLabel();
  $('voiceInfo').parentElement.title=[[full,on?voiceLabel():''].filter(Boolean).join(', '),'Change in Settings'].filter(Boolean).join('\n');   // whole here, as the device's
  $('voiceInfo').parentElement.classList.toggle('named',!!on);
  const bands=wallBandsN();
  $('wallInfo').textContent=(bands>1?bands+' bands':optText(wallLines))+', '+optText(wallWps);
}
[ttsBox,modelSel,elVoice,ttsOutSel,
 sxVoice,cloneStrength,exprTags].forEach(el=>el.addEventListener('change',saveSettings));
// The streaming player routes its output once, at creation, so a device change
// has to be pushed to the live element -- there is no next clip to pick it up.
ttsOutSel.addEventListener('change',rerouteAudioOut);
// Switching backend swaps which controls apply and needs that backend's voice
// roster, which is fetched lazily the first time it's selected.
ttsProv.addEventListener('change',()=>{
  reflectTtsProvider(); saveSettings(); renderStageModels(); renderStrip();
  log('info','TTS backend -> '+(TTS_CHOICES[ttsProv.value]||ttsProv.value));
});
sxVoice.addEventListener('change',()=>{ reflectCloneButtons(); cloneMsg(''); renderStrip(); });
elVoice.addEventListener('change',()=>{ reflectCloneButtons(); cloneMsg(''); renderStrip(); });
// Unticking the accent pass hides its strength, which only means anything to it.
cloneAccent.addEventListener('change',()=>{ reflectTtsProvider(); saveSettings(); });
cloneCapture.addEventListener('click',startVoiceCapture);
cloneTest.addEventListener('click',testCapturedVoice);
cloneDel.addEventListener('click',deleteCapturedVoice);
// The Router needs a translator to send to: greyed out (and unticked) under none, fast.
// It also starts from Soniox's translation, so a caption-only language greys it
// out too (left ticked: it comes back with a language Soniox knows).
export function syncRouterUI(rebuild=true){
  fitLangsToModel();
  routerBox.disabled=nativeMode() || (!several() && !allHeard());   // three or more: a stream each (sxlane.py)
  routerHelp(); modelHelp();
  if(nativeMode() && routerBox.checked){
    routerBox.checked=false; localStorage.setItem('ct_router','0'); pushSettings();
    log('info','Decision Router off: none, fast has no translator to send doubtful segments to');
  }
  syncCutLock();
  renderStageModels();
  // What this Model can write comes first -- rebuilt on a Model change, not
  // while the operator is ticking in the open menu (renderLangUI did that).
  if(rebuild) buildLangMenu();
}
// The Model's help line, for the one that is not a model: what it costs instead.
function modelHelp(){
  $('modelHelp').textContent=!nativeMode() ? ''
    : 'Soniox’s own translation: no model to pay for.'
      +(several() ? ' Each language gets a Soniox stream of its own. Soniox costs once for each language, and once for the original.' : '');
}
// The languages ticked that Soniox does not write, by name: the Model writes them.
function modelOnly(){ return langs.filter(c=>!heardLang(c)).map(c=>LANG_NAMES[c]||c).join(', '); }
// The Router's: what it does, or while it is greyed out, why.
function routerHelp(){
  const help=$('routerHelp'); if(!help) return;
  const model=caps.router_model||'gpt-6-luna', other=modelOnly();
  help.textContent=nativeMode() ? 'Off under none: it needs a Model to send doubtful lines to.'
    : several() ? 'Each language gets a Soniox stream of its own: its translation shows at once, and '+model
      +' sends doubtful lines to the model. Soniox costs once for each language, and once for the original.'
      +(other ? ' '+other+': the model translates every line (Soniox can\'t).' : '')
    : !allHeard() ? 'Off: Soniox can\'t translate into one of the languages ticked.'
    : 'Shows Soniox’s translation at once; '+model+' sends doubtful lines to the model.';
}
routerBox.addEventListener('change',()=>{
  localStorage.setItem('ct_router',routerBox.checked?'1':'0'); pushSettings();
  log('info','Decision Router '+(routerBox.checked?'on: Soniox\'s translation, doubtful segments to '+modelSel.value:'off'));
  syncRouterUI();
  renderStageLat(); renderLatency();
});
modelSel.addEventListener('change',()=>{
  log('info','model → '+modelSel.value);
  syncRouterUI();
  if(nativeMode()) log('info','no LLM: Soniox\'s live translation is cast as the caption');
  renderStageModels();
});
