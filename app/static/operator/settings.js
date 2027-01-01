// The operator's settings. The server keeps them (aron/settings.py), and its copy counts; this
// browser keeps device choices local. The drawer, the knobs and the extra ears.
import {$, autoModeBox, autoPrayerBox, cloneAccent, cloneCapture, cloneDel, cloneStrength, cloneTest,
        debugBtn, delayEl, deviceSel, earsBox, elVoice, exprTags, gainEl, gainV, keyHint, keysBox, langBtn, modelSel, musicGateSel, paceEl, paceV,
        routerBox, speedEl, speedV, steadyBox, sxModelSel, sxVoice, ttsBox, ttsProv,
        voiceFit, voiceprintMatch} from './dom.js';
import {chan} from './chan.js';
import {log, showDiag} from './diag.js';
import {renderLatency, renderStageLat} from './latency.js';
import {nativeMode, renderServices, routerOn, sonioxWritesAll, voiceLabel} from './lights.js';
import {attendant, renderAttendant, savedAttendant} from './attendant.js';
import {caps, LANG_NAMES, listed} from './caps.js';
import {mics, outputs} from './devices.js';
import {buildLangMenu, langs, renderLangUI, setLangs, takeUsed} from './languages.js';
import {autoMode, autoPrayer, renderInput, renderModeUI, savedGates} from './mic.js';
import {listening, listenTitle, renderRecognizer} from './listen.js';
import {layVoices} from './player.js';
import {optText} from './record.js';
import {recAutoBox, recBox, renderRec} from './recording.js';
import {renderLinesSeg, renderWallRate, setWallRate, wallHighlight, wallLines, wallOwnLine, wallRate, wallRateText} from './outputs.js';
import {cloneMsg, deleteCapturedVoice, reflectCloneButtons, reflectTtsProvider, startVoiceCapture,
        reflectFit, testCapturedVoice, ttsProvider} from './voice.js';
import {hearing, ownVoice, reflectMatch} from './speaker.js';
import {renderAsks} from './lanes.js';
import {projectors, renderPlaces, speakers, takePlaces, webSpeech, webText} from './places.js';
import {about, takeAbout} from './about.js';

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
// on it. Its tabs show one part of them at a time. The Settings button at the
// end of the ribbon opens the tab that was open last; each readout under the
// ribbon opens its own, and so does the Diagnostics button.
// Esc, the close button or a click outside closes it.
const TAB_KEY='ct_settab';
const setDrawer=$('settings'), setScrim=$('scrim'), setTabs=[...$('setTabs').querySelectorAll('.dtab')];
let setTab=(()=>{ try{ return localStorage.getItem(TAB_KEY); }catch{ return null; } })();
function showTab(name){
  setTab=setTabs.some(t=>t.dataset.tab===name)?name:setTabs[0].dataset.tab;
  for(const t of setTabs){
    const on=t.dataset.tab===setTab;
    t.setAttribute('aria-selected',on?'true':'false'); t.tabIndex=on?0:-1;
    $('sec-'+t.dataset.tab).hidden=!on;
    if(on && !setDrawer.hidden){ t.focus({preventScroll:true}); t.scrollIntoView({block:'nearest',inline:'nearest'}); }
  }
  $('setPane').scrollTop=0;
  try{ localStorage.setItem(TAB_KEY,setTab); }catch{}
  showDiag(!setDrawer.hidden && setTab==='diag');
}
function setSettingsOpen(open,name){
  // Hand focus back to the page: the shortcuts ignore a focused control.
  if(!open && setDrawer.contains(document.activeElement)) document.activeElement.blur();
  setDrawer.hidden=!open; setScrim.hidden=!open;
  $('setBtn').setAttribute('aria-expanded',open?'true':'false');
  showTab(name||setTab);
}
$('setBtn').addEventListener('click',()=>setSettingsOpen(setDrawer.hidden));
debugBtn.addEventListener('click',()=>setSettingsOpen(true,'diag'));
$('setClose').addEventListener('click',()=>setSettingsOpen(false));
setScrim.addEventListener('click',()=>setSettingsOpen(false));
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !setDrawer.hidden) setSettingsOpen(false); });
for(const b of document.querySelectorAll('.info[data-sec]'))
  b.addEventListener('click',()=>setSettingsOpen(true,b.dataset.sec));
for(const t of setTabs) t.addEventListener('click',()=>showTab(t.dataset.tab));
$('setTabs').addEventListener('keydown',e=>{
  const n=setTabs.length, at=setTabs.findIndex(t=>t.dataset.tab===setTab);
  const to={ArrowDown:at+1,ArrowRight:at+1,ArrowUp:at-1,ArrowLeft:at-1,Home:0,End:n-1}[e.key];
  if(to===undefined) return;
  e.preventDefault(); showTab(setTabs[(to+n)%n].dataset.tab);
});
// Under the Router (and none, fast) Soniox always cuts, so the Pace bar is greyed out: not while
// the Model writes one of the languages alone, one Soniox does not.
export function syncCutLock(){
  paceEl.disabled=sonioxWritesAll();
  renderPaceSeg();
}

// ---- persisted settings ---------------------------------------------------
export function saveSettings(){
  if(setApplying) return;
  const mic=mics.pick;
  try{ localStorage.setItem('ct_audio',JSON.stringify({gain:gainEl.value,device:mic.id,deviceName:mic.name,deviceAlike:mic.alike,...oldOut})); }catch{}
  pushSettings();
}
function readSettings(){
  return {pace:paceEl.value,
           wallWps:wallRate(),wallHighlight:wallHighlight.value,
           wallLines:wallLines.value,wallOwnLine:wallOwnLine.checked,projectors,speakers,
           sxModel:sxModelSel.value||sxModelSel.dataset.want||"",tts:ttsBox.checked,
           langs:langs.join(','),
           // autoMode (may a detector move the badge?) persists; serviceMode
           // itself deliberately does not -- see setServiceMode.
           autoMode,musicGate:musicGateSel.value,autoPrayer,attendant,keys:keysBox.checked,
           model:modelSel.value,
           speed:speedEl.value,voiceDelay:delayEl.dataset.saved?delayEl.value:null,
           elVoice:elVoice.value,
           ears:earsWanted,
           ttsProv:ttsProv.value,sxVoice:sxVoice.value,exprTags:exprTags.checked,voiceSteady:steadyBox.checked,
           voiceFit:voiceFit.value,voiceprintMatch:!!(voiceprintMatch&&voiceprintMatch.checked),
           cloneAccent:cloneAccent.checked,cloneStrength:cloneStrength.value,
           rec:recBox.checked,recAuto:recAutoBox.checked,about,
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
// A table is the same one whatever order its rows are in.
const flat=v=>JSON.stringify(Array.isArray(v) ? v : Object.entries(v).sort());
const setSame=(a,b)=>a===b || (a!=null && b!=null && (typeof a==='object'&&typeof b==='object' ? flat(a)===flat(b) : String(a)===String(b))) || (a==null && b==null);
function allSettings(){
  return {...readSettings(), router:routerBox.checked};
}
// The controls have settled (menus filled): from here a difference is the operator's.
// A menu filled late (voices, devices): what it shows now is not a change either.
export function settingsFilled(...keys){ if(!setReady) return; const s=allSettings(); for(const k of keys) setBase[k]=s[k]; }
export function settingsSettled(){ setBase=allSettings(); setReady=true; oldOutput(); sendSettings(); }
// Until 2026-12-25 the voice had one output, and this browser kept it: up to 3.2.0-alpha.3 by the browser's id for
// it, and no name. Every language that is spoken on this computer's own is spoken there from now on: at once, or as
// soon as it is plugged in (devices.js), unless the table is given an output before that.
let oldOut=null;
export function oldOutput(){
  if(!oldOut || !setReady) return;
  const to=Object.keys(speakers), name=oldOut.ttsOutName||outputs.find(o=>o.id===oldOut.ttsOut)?.name;
  if(!to.some(c=>speakers[c])){
    if(!name || !to.length) return;
    takePlaces('speakers',Object.fromEntries(to.map(c=>[c,name])));
    log('info','the voice stays on '+name);
  }
  forgetOldOutput(); saveSettings();
}
export function forgetOldOutput(){ oldOut=null; }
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
    wallWps:v=>setWallRate(v), wallHighlight:v=>put(wallHighlight,v),
    wallLines:v=>put(wallLines,v), wallOwnLine:v=>tick(wallOwnLine,v),
    langsUsed:v=>takeUsed(v),
    webAsked:v=>takePlaces('webAsked',v),          // before langs: one that came on request does not take the view
    model:v=>put(modelSel,v), langs:v=>setLangs(v.split(',')), router:v=>tick(routerBox,v),
    autoMode:v=>savedGates(v,null), musicGate:v=>put(musicGateSel,v), autoPrayer:v=>savedGates(null,v),
    attendant:v=>{ savedAttendant(v); tick($('attendant'),v); },
    webstream:v=>{},
    projectors:v=>takePlaces('projectors',v), speakers:v=>takePlaces('speakers',v),
    webText:v=>takePlaces('webText',v), webSpeech:v=>takePlaces('webSpeech',v),
    webAsk:v=>tick($('webAsk'),v), webAskAuto:v=>tick($('webAskAuto'),v),
    tts:v=>tick(ttsBox,v), ttsProv:v=>put(ttsProv,v), sxVoice:v=>voice(sxVoice,v), elVoice:v=>voice(elVoice,v),
    exprTags:v=>tick(exprTags,v), voiceSteady:v=>tick(steadyBox,v),
    voiceFit:v=>put(voiceFit,v), voiceprintMatch:v=>tick(voiceprintMatch,v),
    sxModel:v=>put(sxModelSel,v), cloneAccent:v=>tick(cloneAccent,v), cloneStrength:v=>put(cloneStrength,v),
    rec:v=>tick(recBox,v), recAuto:v=>tick(recAutoBox,v), keys:v=>tick(keysBox,v), about:v=>takeAbout(v),
    ears:v=>{ earsWanted=v; renderEars(); },
  };
  setApplying=true;
  try{
    for(const [key,apply] of Object.entries(APPLY))
      if(key in ch && !(key in setTodo) && !(inFlight && key in inFlight)) apply(ch[key]);
    reflectKnobs(); renderLinesSeg(); renderWallRate(); syncEarsUI(); renderRecognizer(); renderAsks();
    renderModeUI(); renderAttendant(); reflectSpeak();
    if('speakers' in ch && listening) layVoices();
    if('keys' in ch) renderKeys();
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
    o.value=c.id; o.textContent=c.label;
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
  mics.pick={id:s.device||'',name:s.deviceName||'',...(s.deviceAlike&&{alike:true})};
  oldOut=s.ttsOut && s.ttsOut!=='default' && s.ttsOut!=='communications' ? {ttsOut:s.ttsOut,ttsOutName:s.ttsOutName} : null;
  reflectKnobs();
}
export function reflectKnobs(){
  gainV.textContent=(gainEl.value>0?'+':'')+gainEl.value+' dB';
  renderPaceSeg();
  speedV.textContent=(speedEl.value/100).toFixed(2)+'×';
  if(!delayEl.dataset.saved&&caps&&caps.voice_delay_s!=null) delayEl.value=Math.min(12,Math.max(6,caps.voice_delay_s));
  const wait=plan.voice?.delay_s ?? caps?.voice_delay_s ?? 12;      // with the extra wait for expression tags
  $('delayV').textContent=wait+' s';
  $('delayHelp').textContent=plan.voice?.styled&&+delayEl.value<wait ? 'Expression tags need at least '+wait+' s'
    : 'Better TTS quality, more latency';
}
[gainEl,paceEl].forEach(el=>el.addEventListener('input',()=>{reflectKnobs();saveSettings();}));
[speedEl].forEach(el=>el.addEventListener('input',()=>{reflectKnobs();saveSettings();}));
delayEl.addEventListener('input',()=>{ delayEl.dataset.saved='1'; reflectKnobs(); saveSettings(); });
exprTags.addEventListener('change',reflectKnobs);
steadyBox.addEventListener('change',()=>{ reflectKnobs(); saveSettings(); });
voiceFit.addEventListener('change',()=>{ reflectFit(); saveSettings(); });
// Pace: who cuts what is said into captions. 0 is Soniox, at the pieces it translates in; the others are the
// server's own rule (aron/pipeline/cut.py PACE), for longer ones and for a language Soniox does not write.
const PACES=['Soniox','Pronto','Moderato','Lento'], PACE_HELP=['Lowest latency','Short captions','Balanced','Long captions, better translation'];
// Seconds from the microphone to the caption, p50 / p90 of the words, with Terra fast; and Soniox's under the Router, and with no Model.
// Four hours of preaching (validation/results/2026-12-28-every-line, and for the other three 2026-12-30-long-captions).
const PACE_S=['2.0 / 3.4 s','2.4 / 4.7 s','2.7 / 5.0 s','2.9 / 5.2 s'], ROUTER_S='1.9 / 3.3 s', NATIVE_S='1.5 / 2.9 s';
/** Where every language is one of those, or the Router has the rest, there is nothing left for Soniox to cut. */
const noneForSoniox=()=>{ const n=(plan.model_only||[]).length; return n>0 && (routerOn() || n===langs.length); };
/** The Pace in use, which is Soniox's under the Router and none, fast. */
export const pace=()=>sonioxWritesAll() ? 0 : +paceEl.value || (noneForSoniox() ? 1 : 0);
const paceSeg=$('paceSeg');
function renderPaceSeg(){
  const locked=paceEl.disabled, now=pace(), others=listed((plan.model_only||[]).map(c=>LANG_NAMES[c]||c));
  paceSeg.classList.toggle('locked',locked);
  for(const b of paceSeg.querySelectorAll('button')){
    b.setAttribute('aria-pressed',+b.dataset.v===now?'true':'false');
    b.querySelector('small').textContent = b.dataset.v!=='0' ? PACE_S[b.dataset.v] : nativeMode() ? NATIVE_S : routerOn() ? ROUTER_S : PACE_S[0];
    b.disabled=locked || b.dataset.v==='0' && noneForSoniox();
  }
  $('paceHelp').textContent=locked ? 'Always Soniox with '+(nativeMode()?'none, fast':'the Decision Router')
    : routerOn() ? 'Only for '+others
    : PACE_HELP[now]+(!now && others ? '. Pronto for '+others : '');
  paceV.textContent=PACES[now];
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
  renderStrip(); renderServices();
}
speakBtn.addEventListener('click',()=>{
  ttsBox.checked=!ttsBox.checked;
  ttsBox.dispatchEvent(new Event('change'));
  speakBtn.blur();   // the shortcuts ignore a focused button (see the keydown handler)
});
ttsBox.addEventListener('change',reflectSpeak);
// The read-only strip under the ribbon: the input, then Voice and Wall as set.
export function renderStrip(){
  $('devName').textContent=optText(deviceSel)||'Default device';                        // a long name ends in …: whole in its tip
  renderInput();
  const o=(ttsProvider()==='soniox'?sxVoice:elVoice).selectedOptions[0];
  // The voice's own name only: ElevenLabs names its voices "George - Warm,
  // Captivating Storyteller" or "Bogdan, voce radio/tv", a captured voice is
  // "Guest speaker · 18 Oct 20:02", and the strip has room for the name (the whole
  // of it is in the tooltip). "Default" names the voice it speaks with (voice.js nameDefault).
  // A speaker who is known by voiceprint is spoken in their own voice (speaker.js).
  const full=!o ? '' : o.value ? o.textContent.replace(/^◉\s*/,'').trim() : (o.dataset.name||'');
  const who=ownVoice()||full.split(/\s+[-–—·]\s+|,\s/)[0], on=ttsBox.checked&&caps.tts, box=$('voiceInfo').parentElement;
  $('voiceInfo').textContent=!on ? 'off' : (who?who+', ':'')+voiceLabel();
  const heard=hearing.who ? 'Hearing '+hearing.who+(hearing.score!=null?' (voiceprint '+hearing.score.toFixed(2)+')':'') : '';
  box.title=[on&&ownVoice()?'Speaking in their own voice, '+voiceLabel():[full,on?voiceLabel():''].filter(Boolean).join(', '),heard,'Change in Settings'].filter(Boolean).join('\n');
  box.classList.toggle('named',!!on);
  $('wallInfo').textContent=optText(wallLines)+', '+wallRateText();
}
[ttsBox,modelSel,elVoice,
 sxVoice,cloneStrength,exprTags].forEach(el=>el.addEventListener('change',saveSettings));
// Keyboard shortcuts on or off (the keys themselves: main.js). A button's tip names its key only
// while the key works: one that reads "(2)" with the keys off would send the operator to a key
// that does nothing.
const KEYS_HELP={on:'Space start/stop · 1 mic on · 2 mute · 3 auto · W clear wall · H transcript · A spoken audio',
                 off:'May conflict with other software'};
export function renderKeys(){
  for(const el of document.querySelectorAll('[data-key]')){
    if(el.dataset.tip==null) el.dataset.tip=el.title;
    el.title=el.dataset.tip.replace(/\.$/,'')+keyHint(el.dataset.key)+'.';
  }
  $('keysHelp').textContent=KEYS_HELP[keysBox.checked?'on':'off'];
  listenTitle(); renderModeUI(); renderRec();
}
keysBox.addEventListener('change',()=>{
  saveSettings(); renderKeys();
  log('info','keyboard shortcuts '+(keysBox.checked?'ON — Space, 1, 2, 3, W, H and A act on this page':'OFF — no key acts on this page'));
});
// Switching backend swaps which controls apply and needs that backend's voice
// roster, which is fetched lazily the first time it's selected.
ttsProv.addEventListener('change',()=>{
  reflectTtsProvider(); saveSettings(); renderServices(); renderStrip();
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
  $('routerHelp').textContent=nativeMode() ? 'Needs a translation model'
    : !plan.router_available ? 'Soniox can’t write these languages'
    : plan.router && plan.marks===false ? 'Only doubtful lines go to the model. Sol 6.2 and Terra also mend punctuation'
    : 'Faster and cheaper, only doubtful lines go to the model';
  $('backupRow').classList.toggle('hide',!plan.backup); $('backupV').textContent=plan.backup||'';
  syncCutLock();
  renderServices();
  // What this Model can write comes first -- rebuilt on a Model change, not
  // while the operator is ticking in the open menu (renderLangUI did that).
  if(rebuild) buildLangMenu();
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
  renderServices();
});
