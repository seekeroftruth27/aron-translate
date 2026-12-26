// The Mic (aron/mic.py): the server decides it from what its detectors hear in this page's
// microphone and what the operator does. This page sends the second, and shows the verdict: the
// Mic button, the operator's Auto / Manual and the Gates.
import {$, autoModeBox, autoPrayerBox, deviceSel, hearChip, keyHint, micAutoBtn, modeInd, musicGateSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {clearLocal, localIssue} from './health.js';
import {saveSettings} from './settings.js';
import {listening} from './listen.js';
import {jEvent, optText} from './record.js';
import {sound} from './sound.js';

// ---- the Mic on the server (aron/mic.py) ------------------------------------------
// The server decides the Mic. This page sends what its operator does, and shows what comes
// back. Without the link the Mic stays where it is, but a mute by hand works at once
// (onPcmFrame sends no audio while it holds here), and the server is told when the link is back.
let micSrv=null;                  // the server's last word
let micOwn=false;                 // something was decided here that the server has not heard of
let micWait=0, micTelling=false, micEpoch=null;
function micNow(){ return {mode:serviceMode,by:modeByDetector===true?'music':modeByDetector||'operator',manual:micManual}; }
function micOnChan(){ return chan.live && !!micSrv && (!listening || !!micSrv.page); }
// Muted here, and the server not told yet: nothing the microphone hears may reach it.
export function micHeldHere(){ return micOwn && !translatingNow(); }
// What the operator does. True: the server decides it, and `show` is how it looks meanwhile.
function micAsk(name,args,show){
  if(!micOnChan()){ micOwn=true; return false; }
  const p=chan.cmd(name,{...args,t:performance.now()});
  const was=micNow();
  micWait++;
  if(show) micShow({...was,...show});
  p.then(()=>null,e=>e).then(e=>{
    micWait--;
    if(e && e.message!=='no answer') log('warn','Mic: '+e.message);
    else if(e){                                   // it stands here, and the server is told when it answers
      micOwn=true;
      micDid([...(micManual&&!was.manual?[{kind:'manual',mode:serviceMode}]:[]), ...(!micManual&&was.manual?[{kind:'auto'}]:[]),
              ...(serviceMode!==was.mode?[{kind:'mode',mode:serviceMode,why:args.why||'back to Auto',by:'operator'}]:[])]);
    }
    micSettle();
  });
  return true;
}
export function micListen(on){
  if(!on) clearLocal('gate');
  if(!chan.live) micOwn=true;
  else if(!on) chan.cmd('listen.stop',{t:performance.now()}).catch(()=>{});
  else micTell(!micOwn);
}
// This page listens. Not fresh: it has been, and the server does not know what it has.
function micTell(fresh){
  if(micTelling) return;
  micTelling=true; micOwn=false;
  chan.cmd('listen.start',{t:performance.now(),
      ...(fresh?{}:{mic:{...micNow(),since:lastModeAt}})})
    .then(()=>true,e=>{ if(e.message!=='no answer'){ log('warn','Mic: '+e.message); return false; } micOwn=true; return true; })
    .then(again=>{ micTelling=false; if(again) micSettle(); });
}
function micSettle(why){
  if(!micSrv || !chan.live || micTelling) return;
  if(listening && (!micSrv.page || micOwn)) return micTell();
  if(!listening && micSrv.page===chan.client) return micListen(false);            // stopped while the link was down
  if(!listening && micOwn){ micOwn=false; if(serviceMode!==micSrv.mode){ micAsk('mic.set',{mode:serviceMode}); return; } }
  if(!micWait) micShow(micSrv);
}
function micShow(s){
  if(s.mode!==serviceMode) lastModeAt=performance.now();
  serviceMode=s.mode; micManual=s.manual; modeByDetector=s.by==='music'?true:s.by==='prayer'?'prayer':false;
  renderModeUI();
}
// What the server says happened: the record and the log keep it as they always have.
function micDid(did){
  for(const d of did||[]){
    if(d.kind==='mode'){
      jEvent('mode',{mode:d.mode,...(d.why?{why:d.why}:{}),by:d.by==='prayer'?'prayer detector':d.by==='music'?'detector':'operator'});
      log('info','service mode → '+MODE_LABEL[d.mode].toUpperCase()+(d.mode==='speaking'?' — translating':' — pipeline held')+(d.why?' ('+d.why+')':''));
    }else if(d.kind==='manual'){ jEvent('manual',{mode:d.mode}); log('info','Mic on Manual — the Gates leave it to you until you tap Auto'); }
    else if(d.kind==='auto'){ jEvent('auto',{}); log('info','Mic back on Auto — '+gateNames()+' move it'); }
  }
}
// A Gate whose detector has gone quiet can neither mute nor unmute.
let deafSaid='';
function sayDeaf(){
  const d=micOnChan() && listening ? micSrv.deaf.filter(k=>micSrv.gates[k]).map(k=>k==='music'?'Gate music':'Gate prayer') : [], deaf=d.join(' and ');
  // With no sound at all neither has any, and the server says that itself (aron/mic.py): this is one detector's.
  if(deaf && !micSrv.deaf.includes('prayer')) localIssue('gate','warn',deaf+' hears nothing',
    'No readings come from its detector, so the Mic stays where it is: mute and unmute it by hand. Start Áron again after the service.');
  else clearLocal('gate');
  if(deaf===deafSaid) return;
  deafSaid=deaf;
  if(listening) log(deaf?'warn':'info',deaf ? deaf+': no readings from the detector, so the Mic stays where it is' : 'the Gates hear again');
}
chan.on('mic.changed',d=>{
  const {did,...s}=d; micSrv=s;
  micDid(did);
  micSettle();
  sayDeaf();
});
chan.on('snapshot:mic',d=>{ micSrv=d; micSettle(); });
chan.on('welcome',(_,m)=>{
  const anew=m.epoch!==micEpoch;
  if(anew){ micEpoch=m.epoch; micSrv=null; }
  setTimeout(micSettle,0);
});
// ---- end of the Mic on the server ----

// ---- service mode: what the room is doing ---------------------------------
// A church service is not one continuous act of speech. Singing and prayer both
// reach the microphone, both transcribe fine, and neither wants translating: a
// hymn on the wall in prose is noise, and nobody reading the captions is served
// by a prose translation of a chorus.
//
// So the mode gates the WHOLE PIPELINE, not just the translator: in a held mode
// the Soniox socket is closed too, so a song costs nothing at all -- no STT
// minutes, no translation calls, no voice. The microphone and the detector keep
// running (that is how the hold ends), but nothing downstream of them does.
// A line or two may slip across each transition; that is the accepted price of
// not paying for the whole song.
//
// MANUAL override plus the YAMNet detector (see "music detector" below).
// setServiceMode is deliberately the single entry point, so the detector and the
// operator go through the same door and the override never needs special-casing.
//
// THREE states. Prayer was dropped once as "ordinary speech acoustically, no
// detector"; it came back (2026-11-04, experimental) for COMMUNAL prayer, which is
// not ordinary speech -- a room of voices at once -- and has its own detector
// (see "prayer detector"). There is no manual button for it: the Mic button
// mutes as Music, which holds the same way.
//
// The default is SPEAKING and it is never persisted. The two error directions
// are wildly asymmetric -- holding a hymn wastes nothing, while a mode left shut
// across a page reload takes the sermon off the wall in front of the room and
// looks like a crash. Reloading into "translate everything" is the failure we
// can afford.
export const MODE_LABEL={speaking:'Speaking',singing:'Music',prayer:'Prayer'};
// What the target cell says when the gate held a unit. Phrased as a state of the
// room, not as an error -- see .line.tgt.skip.
export let serviceMode='speaking';
// The music gate can move the microphone mode. Manual mute remains available.
// Persisted (the operator's standing preference), unlike serviceMode itself.
export let autoMode=false;
// The same, for the prayer detector (Gate prayer, experimental). Separate, so a
// church can gate music without trusting the newer detector, or the other way.
export let autoPrayer=false;
export function savedGates(music,prayer){                  // as the page opens (loadSettings)
  if(music!=null) autoMode=!!music;
  if(prayer!=null) autoPrayer=!!prayer;
}
// Who put the mode where it is. Only matters when Gate music is switched OFF:
// a hold the DETECTOR placed has just lost the thing that would have lifted it
// (setServiceMode refuses detector calls while auto is off), so it would sit
// shut with the socket closed and no captions until someone noticed the badge.
// A hold the OPERATOR placed is an instruction and stays put.
export let modeByDetector=false;   // false (operator), true (music detector) or 'prayer'
// When the mode last moved, for any reason. The detectors treat this as an
// anti-strobe guard: MD_GUARD_MS between one move and the next.
let lastModeAt=0;
// ---- the operator's Auto / Manual -------------------------------------------
// With a Gate on (Gate music, Gate prayer), the Mic is in one of two hands:
//   AUTO    the Gates move it: a song or a praying room mutes it, speech unmutes it.
//   MANUAL  only the operator does. A click on the Mic (or key 1/2, with Keyboard shortcuts on)
//           sets it AND takes it into Manual; it stays there until the Auto chip beside the
//           Mic (or key 3) hands it back. One rule: touched it, it's yours until Auto.
// This replaced a "pin" (2026-11-15) that let go by itself once the Gates heard the
// same thing as the operator: it fixed the unmute that muted again during a song,
// but nobody could tell from the button when it would let go (2026-11-16).
// With no Gate on there is nothing to hand it to: no Manual, no chip.
export let micManual=false;
function gatesOn(){ return autoMode||autoPrayer; }
function gateNames(){ return [autoMode&&'Gate music',autoPrayer&&'Gate prayer'].filter(Boolean).join(' and '); }
export function operatorMode(m,why){
  if(!MODE_LABEL[m]) return;
  if(micAsk('mic.set',{mode:m,why:why==='key'?'key':'operator'},{mode:m,...(m===serviceMode?{}:{by:'operator'}),manual:micManual||gatesOn()})) return;
  if(gatesOn() && !micManual){
    micManual=true;
    jEvent('manual',{mode:m});
    log('info','Mic on Manual — the Gates leave it to you until you tap Auto');
  }
  if(m===serviceMode){ renderModeUI(); return; }   // pressing 1 while on still takes it to Manual
  setServiceMode(m,why);
}
// The Auto chip, or key 3: the Gates take the Mic back, acting on what they hear now.
export function micToAuto(){
  if(!micManual) return;
  if(micAsk('mic.auto',{},{manual:false,...(serviceMode!=='singing'?{}:autoMode?{by:'music'}:{mode:'speaking',by:'operator'})})) return;
  micManual=false;
  jEvent('auto',{});
  log('info','Mic back on Auto — '+gateNames()+' move it');
  if(serviceMode==='singing'){
    // A mute the operator placed becomes Gate music's, to end when it hears speech.
    // With Gate music off nothing could ever lift it, so Auto unmutes it at once.
    if(autoMode) modeByDetector=true;
    else { renderModeUI(); setServiceMode('speaking','back to Auto'); return; }
  }
  renderModeUI();
}
function micToManual(){
  if(micManual || !gatesOn()) return;
  if(micAsk('mic.manual',{},{manual:true})) return;
  micManual=true;
  jEvent('manual',{mode:serviceMode});
  log('info','Mic on Manual — the Gates leave it to you until you tap Auto');
  renderModeUI();
}
// A Gate switched on or off: with none left there is no Auto to return to.
function gatesChanged(){ if(!gatesOn()) micManual=false; renderModeUI(); }
// Every listening session starts with the Gates in charge (Auto).
export function gatesInCharge(){ micManual=false; renderModeUI(); }
// ---- end of the operator's Auto / Manual ----
export function translatingNow(){ return serviceMode==='speaking'; }
// The operator's move, made here: with the link it is the server's to make (micAsk), and
// this does it only without one. It stands here until the server is told.
function setServiceMode(m,why){
  if(!MODE_LABEL[m] || m===serviceMode) return;
  micOwn=true;
  serviceMode=m; lastModeAt=performance.now(); modeByDetector=false;
  jEvent('mode',{mode:m,...(why?{why}:{}),by:'operator'});
  renderModeUI();
  log('info','service mode → '+MODE_LABEL[m].toUpperCase()
      +(translatingNow()?' — translating':' — pipeline held')
      +(why?' ('+why+')':''));
}
// The Mic button in the ribbon is the mode's face: Mic on = speaking, the whole
// pipeline running; Muted = held (music), costing nothing. Beside it, with a Gate
// on, the chip says whose it is: Auto (the Gates') or Manual (the operator's).
export function renderModeUI(){
  const held=!translatingNow();
  modeInd.querySelector('.mt').textContent=held?'Muted':'Mic on';
  modeInd.setAttribute('aria-pressed',held?'true':'false');
  const gates=gateNames();
  modeInd.title=(held
      ? 'Muted: the pipeline is held and costs nothing. Click to unmute'+keyHint('1')+'.'
      : 'Mic on: the full pipeline is running. Click to mute it, e.g. for music'+keyHint('2')+'.')
    +(!gates?'':micManual?'\nAuto is off: '+gates+' leave it to you. Tap Auto'+keyHint('3')+' to hand it back.'
      :'\nAuto: '+gates+' move it. A click sets it yourself and turns Auto off.');
  micAutoBtn.hidden=!gates;
  $('micSplit').classList.toggle('solo',!gates);
  micAutoBtn.classList.toggle('on',!micManual);
  micAutoBtn.setAttribute('aria-pressed',micManual?'false':'true');
  micAutoBtn.title=micManual
    ? 'Auto is off: you move the Mic; '+gates+' only watch. Tap to hand it back'+keyHint('3')+'.'
    : 'Auto: '+gates+' move the Mic. Muting or unmuting it yourself turns Auto off.';
  autoModeBox.checked=autoMode; autoPrayerBox.checked=autoPrayer;
  renderMusicGate();
  renderInput();
}
/** The input, at the head of the strip: which it is, whether it is heard, and what the detectors make of it. */
export function renderInput(){
  $('inputTip').title=[optText(deviceSel)||'Default device',
    !listening ? '' : translatingNow() ? 'Listening' : modeByDetector==='prayer' ? 'Muted for prayer by Gate prayer' : modeByDetector ? 'Muted for music by Gate music' : 'Muted',
    'Music detector: '+(sound.music==='error' ? 'unavailable' : sound.music)].filter(Boolean).join('\n');
  renderHearChip();
}
// Talk over music, Gate music's Loose or Tight: two stops over the hidden #musicGate, which the
// settings keep. The server's Mic decides with it (aron/mic.py); this only shows and sets it.
const MUSIC_GATE_HELP={loose:'Keeps the mic on for talk over soft music', tight:'Mutes for any music'};
export function renderMusicGate(){
  const v=musicGateSel.value==='loose'?'loose':'tight', seg=$('musicGateSeg');
  seg.classList.toggle('locked',!autoMode);
  for(const b of seg.querySelectorAll('button')){ b.setAttribute('aria-pressed',b.dataset.v===v?'true':'false'); b.disabled=!autoMode; }
  $('musicGateHelp').textContent=autoMode?MUSIC_GATE_HELP[v]:'Needs Gate music';
}
for(const b of $('musicGateSeg').querySelectorAll('button')) b.addEventListener('click',()=>{
  if(!autoMode || musicGateSel.value===b.dataset.v) return;
  musicGateSel.value=b.dataset.v;
  musicGateSel.dispatchEvent(new Event('change'));
});
musicGateSel.addEventListener('change',()=>{
  saveSettings();
  renderMusicGate();
  log('info','talk over music: '+(musicGateSel.value==='loose'?'LOOSE — someone talking over soft music stays on':'TIGHT — any music mutes the mic'));
});
// The label right of the level bar: what the detectors hear, as the server judges their
// readings (aron/mic.py). Speech by default while listening; hidden (its place kept) when
// not. A Gate's own mute wins; otherwise music before prayer (a song scores as prayer too,
// and the music detector is the one that owns it).
function renderHearChip(){
  let label='', holding=false, why='';
  const srv=micSrv||{}, music=srv.hears==='music', prayer=srv.hears==='prayer', talk=srv.hears==='talk', held=!!srv.held_back;
  if(listening && serviceMode==='singing' && modeByDetector===true){ label='Music'; holding=true; why='Gate music is muting the mic for music.'; }
  else if(listening && serviceMode==='prayer'){ label='Prayer'; holding=true; why='Gate prayer is muting the mic for communal prayer.'; }
  else if(listening && music){ label='Music?'; why=micManual&&autoMode?'Music heard. The Mic\'s Auto is off, so Gate music leaves it: tap Auto to let it mute.':autoMode?'Music heard: Gate music mutes the mic if it lasts.':'Music heard. Gate music is off, so the mic stays on.'; }
  else if(listening && prayer){ label='Prayer?'; why=micManual&&autoPrayer?'Communal prayer heard. The Mic\'s Auto is off, so Gate prayer leaves it: tap Auto to let it mute.':autoPrayer?'Communal prayer heard: Gate prayer mutes the mic if it lasts.':'Communal prayer heard. Gate prayer is off, so the mic stays on.'; }
  else if(listening && talk){ label='Talk'; why='Someone is talking over music: Gate music, on Loose (Talk over music), lets it through.'; }
  else if(held){ label='Speech'; why='One voice is speaking and the Mic is muted by hand: tap the Mic'+keyHint('1')+' to unmute.'; }
  else if(listening){ label='Speech'; why='Neither music nor communal prayer heard.'; }
  if(hearChip.textContent!==label) hearChip.textContent=label;
  hearChip.hidden=!label;
  hearChip.classList.toggle('holding',holding);
  hearChip.title=why;
  // Manual with the Mic on while a Gate hears what it would mute for: the Auto chip
  // pulses, so a Manual left on from the last song doesn't let the next one through.
  const nudge=!!srv.nudge;
  if(nudge!==micAutoBtn.classList.contains('nudge')){
    micAutoBtn.classList.toggle('nudge',nudge);
    if(nudge) log('info','Mic is on Manual and '+(music?'music':'communal prayer')+' is playing — tap Auto to let the Gate mute it');
  }
  // The other way round: muted by hand and someone has started speaking. The Mic
  // pulses, so a mute left on after the song doesn't hold the preacher back.
  if(held!==modeInd.classList.contains('nudge')){
    modeInd.classList.toggle('nudge',held);
    if(held){ log('info','Someone is speaking and the Mic is muted by hand — tap the Mic'+keyHint('1')+' to unmute'); jEvent('held_back',{}); }
  }
}
micAutoBtn.addEventListener('click',()=>{ micManual?micToAuto():micToManual(); micAutoBtn.blur(); });
modeInd.addEventListener('click',()=>{
  operatorMode(translatingNow()?'singing':'speaking','operator');
  // Hand focus back to the document: the global keydown handler ignores events
  // targeted at a BUTTON, so this left focused would eat the very shortcut (1)
  // the operator reaches for next to reopen the gate.
  modeInd.blur();
});
autoModeBox.addEventListener('change',()=>{
  autoMode=autoModeBox.checked;
  const srv=micOnChan();
  saveSettings();
  renderModeUI();
  log('info','gate music '+(autoMode
      ? 'ON — the music detector may hold the pipeline by itself'
      : 'OFF — the mode moves only when you move it'));
  // Switched off while Gate music holds the Mic: unticking the box means "stop gating
  // music", so its hold goes. The server does that itself; without the link it is done
  // here, and the server told when it is back. An operator's own hold is untouched.
  if(!autoMode && !srv && !translatingNow() && modeByDetector===true) setServiceMode('speaking','gate music switched off');
  if(!srv) gatesChanged();    // no Gate left: no Manual
});
autoPrayerBox.addEventListener('change',()=>{
  autoPrayer=autoPrayerBox.checked;
  const srv=micOnChan();
  saveSettings();
  renderModeUI();
  log('info','gate prayer '+(autoPrayer
      ? 'ON — the prayer detector may hold the pipeline by itself (experimental)'
      : 'OFF'));
  // As for Gate music: switching it off releases a hold the detector placed.
  if(!autoPrayer && !srv && serviceMode==='prayer' && modeByDetector==='prayer') setServiceMode('speaking','gate prayer switched off');
  if(!srv) gatesChanged();
});
