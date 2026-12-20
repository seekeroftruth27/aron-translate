// The operator's settings. The server keeps them (aron/settings.py), and its copy counts; this
// browser keeps device choices local. The drawer, the knobs and the extra ears.
import {$, autoModeBox, autoPrayerBox, cloneAccent, cloneCapture, cloneDel, cloneStrength, cloneTest,
        delayEl, deviceSel, earsBox, elVoice, exprTags, gainEl, gainV, langBtn, modelSel, musicGateSel, paceEl, paceV,
        ppStream, routerBox, speedEl, speedV, steadyBox, sxModelSel, sxVoice, ttsBox, ttsOutSel, ttsProv,
        voiceFit, voiceprintMatch} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderLatency, renderStageLat} from './latency.js';
import {nativeMode, renderStageModels, routerOn, sonioxWritesAll, voiceLabel} from './lights.js';
import {attendant, renderAttendant, savedAttendant} from './attendant.js';
import {caps, LANG_NAMES} from './caps.js';
import {buildLangMenu, langs, renderLangUI, setLangs, several} from './languages.js';
import {autoMode, autoPrayer, renderModeUI, savedGates} from './mic.js';
import {paceName, syncSxModelHelp} from './listen.js';
import {optText} from './record.js';
import {recAutoBox, recBox} from './recording.js';
import {renderLinesSeg, takeWallpaper, wallBands, wallBandsN, wallDwell, wallHighlight, wallLines, wallpaperId,
        wallStrip, wallWps} from './outputs.js';
import {cloneMsg, deleteCapturedVoice, reflectCloneButtons, reflectTtsProvider, startVoiceCapture,
        reflectFit, testCapturedVoice, ttsProvider} from './voice.js';
import {rerouteAudioOut, voiceDelayS, voiceStyled} from './player.js';
import {reflectMatch} from './speaker.js';
import {renderAsks, takeLanes, webSpeech, webText} from './lanes.js';

export let earLabels={};         // ear name -> label, from /caps
let earsWanted=[];        // the ticked ears (saved; applied when available)
export function selectedEars(){ return [...earsBox.querySelectorAll('input:checked')].map(i=>i.value); }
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
  if(setApplying) return;
  try{ localStorage.setItem('ct_audio',JSON.stringify({gain:gainEl.value,device:deviceSel.value,ttsOut:ttsOutSel.value})); }catch{}
  pushSettings();
}
function readSettings(){
  return {pace:paceEl.value,
           wallWps:wallWps.value,wallDwell:wallDwell.value,wallHighlight:wallHighlight.value,
           wallLines:wallLines.value,wallBands:wallBands.value,wallpaper:wallpaperId(),
           wallStrip:wallStrip.checked,
           sxModel:sxModelSel.value||sxModelSel.dataset.want||"",tts:ttsBox.checked,
           langs:langs.join(','),
           // autoMode (may a detector move the badge?) persists; serviceMode
           // itself deliberately does not -- see setServiceMode.
           autoMode,musicGate:musicGateSel.value,autoPrayer,attendant,
           model:modelSel.value,
           speed:speedEl.value,voiceDelay:delayEl.dataset.saved?delayEl.value:null,
           elVoice:elVoice.value,
           ears:earsWanted,
           ttsProv:ttsProv.value,sxVoice:sxVoice.value,exprTags:exprTags.checked,voiceSteady:steadyBox.checked,
           voiceFit:voiceFit.value,voiceprintMatch:!!(voiceprintMatch&&voiceprintMatch.checked),
           cloneAccent:cloneAccent.checked,cloneStrength:cloneStrength.value,
           rec:recBox.checked,recAuto:recAutoBox.checked,
           webText:webText.slice(),webSpeech:webSpeech.slice(),
           webAsk:$('webAsk').checked,webAskAuto:$('webAskAuto').checked};
}
// Each action sends one delta. A reconnect retains unsent edits, never stale tab defaults.
export let setSrv={}, setBase={}, setTodo={}, setApplying=false, setReady=false, plan={};
let inFlight=null, waitingForGap=false;
export function showPending(waiting=waitingForGap){
  waitingForGap=waiting;
  const note=$('pendingTargets');
  if(!note) return;
  const unsent=!!inFlight || !!Object.keys(setTodo).length;
  note.hidden=!unsent && !waiting;
  note.title=unsent ? 'Waiting for the engine to accept these settings' : 'The engine will switch at the next pause';
}
const setSame=(a,b)=>a===b || (a!=null && b!=null && (Array.isArray(a)||Array.isArray(b) ? JSON.stringify(a)===JSON.stringify(b) : String(a)===String(b))) || (a==null && b==null);
function allSettings(){
  return {...readSettings(), router:routerBox.checked, ppstream:ppStream.checked};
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
  showPending();
  if(inFlight || !chan.live) return;
  for(const k of Object.keys(setTodo)) if(setSame(setTodo[k],setSrv[k])) delete setTodo[k];
  if(!Object.keys(setTodo).length) return showPending();
  const changes=inFlight=setTodo; setTodo={};
  chan.cmd('settings.set',{changes}).then(
    ()=>{
      inFlight=null;
      // The engine can normalize a delta, or a second tab may have edited it meanwhile.
      const corrected=Object.keys(changes).filter(k=>k in setSrv && !setSame(changes[k],setSrv[k]));
      if(corrected.length) applySettings(Object.fromEntries(corrected.map(k=>[k,setSrv[k]])));
      sendSettings();
    },
    e=>{
      inFlight=null;
      if(e.message==='no answer'){ setTodo={...changes,...setTodo}; setTimeout(sendSettings,1000); return; }
      log('warn','setting refused: '+e.message);
      applySettings(setSrv);
      sendSettings();
    });
}
function applySettings(ch){
  const tick=(el,v)=>{ if(el) el.checked=!!v; };
  const put=(el,v)=>{ if(el && v!=null) el.value=String(v); };
  const voice=(el,v)=>{ el.dataset.want=v; if([...el.options].some(o=>o.value===v)) put(el,v); };
  const APPLY={
    pace:v=>put(paceEl,v), speed:v=>put(speedEl,v),
    voiceDelay:v=>{ if(v==null) delete delayEl.dataset.saved; else { delayEl.dataset.saved='1'; put(delayEl,v); } },
    wallWps:v=>put(wallWps,v), wallDwell:v=>put(wallDwell,v), wallHighlight:v=>put(wallHighlight,v),
    wallLines:v=>put(wallLines,v), wallBands:v=>put(wallBands,v), wallpaper:v=>takeWallpaper(v), wallStrip:v=>tick(wallStrip,v),
    webAsked:v=>takeLanes('webAsked',v),          // before langs: one that came on request does not take the view
    model:v=>put(modelSel,v), langs:v=>setLangs(v.split(',')), router:v=>tick(routerBox,v),
    autoMode:v=>savedGates(v,null), musicGate:v=>put(musicGateSel,v), autoPrayer:v=>savedGates(null,v),
    attendant:v=>{ savedAttendant(v); tick($('attendant'),v); },
    ppstream:v=>tick(ppStream,v), webstream:v=>{},
    webText:v=>takeLanes('webText',v), webSpeech:v=>takeLanes('webSpeech',v),
    webAsk:v=>tick($('webAsk'),v), webAskAuto:v=>tick($('webAskAuto'),v),
    tts:v=>tick(ttsBox,v), ttsProv:v=>put(ttsProv,v), sxVoice:v=>voice(sxVoice,v), elVoice:v=>voice(elVoice,v),
    exprTags:v=>tick(exprTags,v), voiceSteady:v=>tick(steadyBox,v),
    voiceFit:v=>put(voiceFit,v), voiceprintMatch:v=>tick(voiceprintMatch,v),
    sxModel:v=>put(sxModelSel,v), cloneAccent:v=>tick(cloneAccent,v), cloneStrength:v=>put(cloneStrength,v),
    rec:v=>tick(recBox,v), recAuto:v=>tick(recAutoBox,v),
    ears:v=>{ earsWanted=v; renderEars(); },
  };
  setApplying=true;
  try{
    for(const [key,apply] of Object.entries(APPLY))
      if(key in ch && !(key in setTodo) && !(inFlight && key in inFlight)) apply(ch[key]);
    reflectKnobs(); renderLinesSeg(); syncEarsUI(); syncSxModelHelp(); renderAsks();
    renderModeUI(); renderAttendant(); reflectSpeak();
    syncRouterUI('model' in ch);
    if(!('model' in ch)) renderLangUI();
    renderStrip();
    if(caps.tts && ('ttsProv' in ch || 'cloneAccent' in ch)) reflectTtsProvider();
    if('voiceprintMatch' in ch) reflectMatch();
    if(caps.tts) reflectFit();
  }finally{ setApplying=false; setBase=allSettings(); }
}
// A pending edit in this tab survives a catalogue refresh on reconnect.
export let menu={};
function fillOptions(select, choices){
  const saved=select.value;
  select.innerHTML='';
  for(const c of choices){
    const o=document.createElement('option');
    o.value=c.id; o.textContent=c.label; o.title=c.hint||'';
    o.dataset.provider=c.provider;
    select.appendChild(o);
  }
  if(choices.some(c=>c.id===saved)) select.value=saved;
}
export function takeSettings(d){
  // The first WebSocket snapshot often confirms the exact settings just read from /caps.
  if(setReady && !inFlight && !Object.keys(setTodo).length && d.menu
      && JSON.stringify([setSrv,menu,plan])===JSON.stringify([d.values,d.menu,d.plan])) return;
  if(d.menu){
    menu=d.menu;
    fillOptions(modelSel,menu.models);
    fillOptions(ttsProv,menu.voices);
    $('ttsProvWrap').style.display=menu.voices.length>1 ? '' : 'none';
  }
  setSrv={...d.values}; plan=d.plan||{};
  applySettings(setSrv);
}
chan.on('settings.changed',d=>{
  setSrv={...setSrv,...d.changes};
  if(d.menu){ menu=d.menu; fillOptions(modelSel,menu.models); }
  if(d.plan) plan=d.plan;
  applySettings(d.changes);
});
chan.on('snapshot:settings',takeSettings);
chan.on('welcome',()=>setTimeout(sendSettings,0));
export function pushSettings(){ sendSettings(); }
export function loadSettings(){
  let s={}; try{ s=JSON.parse(localStorage.getItem('ct_audio')||localStorage.getItem('ct_settings')||'{}')||{}; }catch{}
  if(s.gain!=null) gainEl.value=s.gain;
  deviceSel.dataset.want=s.device||'';
  ttsOutSel.dataset.want=s.ttsOut||'';
  reflectKnobs();
}
export function reflectKnobs(){
  gainV.textContent=(gainEl.value>0?'+':'')+gainEl.value+' dB';
  renderPaceSeg();
  speedV.textContent=(speedEl.value/100).toFixed(2)+'×';
  if(!delayEl.dataset.saved&&caps&&caps.voice_delay_s!=null) delayEl.value=Math.min(12,Math.max(6,caps.voice_delay_s));
  const wait=voiceDelayS();
  $('delayV').textContent=wait+' s';
  $('delayHelp').textContent=voiceStyled()&&+delayEl.value<wait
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
    : (routerOn()?'For '+modelOnly()+' only: Soniox’s own segments set the others. ':'')+(PACE_HELP[paceName()]||'');
  paceV.textContent=paceName();
}
for(const b of paceSeg.querySelectorAll('button')) b.addEventListener('click',()=>{
  if(paceEl.disabled || paceEl.value===b.dataset.v) return;
  paceEl.value=b.dataset.v;
  paceEl.dispatchEvent(new Event('input'));
});
// Languages on request (aron/asks.py): the switch, and under it whether they join by themselves.
for(const id of ['webAsk','webAskAuto']) $(id).addEventListener('change',()=>{
  renderAsks(); saveSettings();
  log('info',id==='webAsk' ? 'languages on request '+($(id).checked?'ON':'OFF')
                           : 'languages asked for '+($(id).checked?'join by themselves':'wait for a click'));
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
  log('info','TTS backend -> '+voiceLabel());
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
  routerBox.disabled=!plan.router_available;
  routerHelp(); modelHelp();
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
      +(several() ? ' Soniox bills each stream: two targets share one, translating both ways. Three or more use one per target not being spoken. A guest in another language opens one per target until they finish.' : '');
}
// The languages ticked that Soniox does not write, by name: the Model writes them.
function modelOnly(){ return (plan.model_only||[]).map(c=>LANG_NAMES[c]||c).join(', '); }
// The Router's: what it does, or while it is greyed out, why.
function routerHelp(){
  const help=$('routerHelp'); if(!help) return;
  const model=caps.router_model||'gpt-6-luna', other=modelOnly();
  help.textContent=nativeMode() ? 'Choose a translation model to use the Router.'
    : !plan.router_available ? 'These targets all need a translation model.'
    : (several() ? 'Two targets share one Soniox stream; three or more use one per target not being spoken. ' : '')
      +model+' sends doubtful lines to the model.'+(other ? ' The model translates every line into '+other+'.' : '');
}
routerBox.addEventListener('change',()=>{
  pushSettings();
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
