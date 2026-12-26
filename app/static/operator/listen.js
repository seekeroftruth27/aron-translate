// Start and Stop on the operator page: the button and the clock, and what the microphone's stream
// (shared/capture.js) asks of this page and tells it.
import {$, deviceSel, gainEl, keyHint, levelEl, listenBtn, paceEl, statusEl, sxModelSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderServices, setLight, sonioxWritesAll} from './lights.js';
import {caps} from './caps.js';
import {dirLabel} from './languages.js';
import {gatesInCharge, micHeldHere, micListen, renderInput, translatingNow} from './mic.js';
import {mics, refreshDevices} from './devices.js';
import {saveSettings} from './settings.js';
import {engHere, resetSegCount, segCount} from './transcript.js';
import {otherListening} from './health.js';
import {hushVoices, resetVoices} from './player.js';
import {engineSocket, listening, meter, page, start as open, stop} from '../shared/capture.js';

export {engineSocket, listening, micStream, startAlone, stop} from '../shared/capture.js';

// Settings › Speech-to-text names what hears, also where there is nothing to choose. The server
// offers only stt-rt-v6 (Soniox drops v5 in February 2027), and a menu shows where .env's
// CT_SONIOX_MODEL names another to try. v6 against v5: validation/results/2026-11-03-soniox-v6/.
export function sxModel(){ return sxModelSel.value||caps.soniox_model||''; }
export function renderRecognizer(){
  const on=!!caps.stt_stream, menu=on && sxModelSel.options.length>1;
  $('sxModelV').textContent=on ? 'Soniox '+sxModel().replace(/^stt-rt-/,'') : 'Off';
  $('sxModelV').classList.toggle('hide',menu); sxModelSel.classList.toggle('hide',!menu);
  $('sxModelHelp').textContent=on ? '' : 'Add SONIOX_API_KEY to .env';
}

export async function start(){
  if(!caps.stt_stream){ statusEl.textContent='No Soniox key: add SONIOX_API_KEY to .env and restart.'; return; }
  return open();
}
Object.assign(page,{
  device:()=>deviceSel.value, db:()=>gainEl.value, held:micHeldHere, about:()=>sxModel()+' · '+dirLabel(),
  opened:refreshDevices,
  began(){
    statusEl.textContent='';               // why it did not start the last time
    resetVoices();   // last session's unfinished batches must not hold up this one
    resetSegCount();
    gatesInCharge();
    setListenUI(true); micListen(true);
  },
  ended(why){
    micListen(false);                      // taken over: the server's Mic is the other page's, and takes no notice
    levelEl.style.width='0%';
    setListenUI(false);
    if(why==='stop'){
      statusEl.textContent='';             // clear any error from the session just ended
      if(!engineSocket()) log('info','stopped · '+segCount+' segment(s)');   // the server's pipeline says how many itself
    }else hushVoices();
    setLight('stt');
  },
  level(rms){                              // the input meter: no speech is told from noise here
    const p=meter(rms);
    levelEl.style.width=(p*100).toFixed(0)+'%';
    // Amber while the pipeline is held, so the bar itself says which mode it is in
    // and not merely that sound is arriving. Translucent by design: the mode text
    // sits on top of this fill in bright amber, and a solid one would swallow it.
    levelEl.style.background = !translatingNow() ? 'var(--meter-gated)'
                             : p>0.15 ? 'var(--meter-on)' : 'var(--meter-off)';
  },
  light:(state,text)=>setLight('stt',state,text),
  say(text){ if(text || statusEl.textContent.startsWith('No captions')) statusEl.textContent=text; },
  back:id=>mics.back(id),
});
// Start by hand (the button, Space): with another page or another Áron listening, ask first.
// Rejoining after a reload does not ask: that is this service carrying on.
export function userStart(){
  if(listening) return stop();
  const here=engHere && engHere.listening && engHere.audio && engHere.client!==chan.client;
  const other=otherListening();
  if(here||other){
    const what=here?'Áron is already listening in another window or tab of this computer.':other+'.';
    if(!confirm(what+'\n\nStart here too? '+(here?'That window will stop, and this one takes the service over.'
                                                   :'Two at once can put two voices in the room and two feeds on the wall.'))) return;
  }
  return start();
}
// Attach the core control FIRST so nothing later can leave it dead.
// start()/stop() are hoisted function declarations, so this is safe here.
listenBtn.addEventListener('click',()=>userStart());
// Start/Stop and the header's Live clock.
let liveSince=0;
export let ytStartGuess=0;   // when listening first started today: YouTube's default "stream started at"
export function listenTitle(on=listening){ listenBtn.title=(on?'Stop listening':'Start listening')+keyHint('Space'); }
function setListenUI(on){
  listenBtn.classList.toggle('on',on);
  $('listenTxt').textContent=on?'Stop':'Start';
  listenTitle(on);
  liveSince=on?Date.now():0;
  if(on && !ytStartGuess) ytStartGuess=liveSince;
  $('onAir').classList.toggle('hide',!on); $('readyTag').classList.toggle('hide',on);
  // Stopped: the translator's light and the voice's go grey with Soniox's (a call still
  // in flight lights them again when it answers).
  if(!on) for(const part of ['llm','tts']) setLight(part);
  tickClock(); renderInput(); renderServices();
}
function tickClock(){
  if(!liveSince) return;
  const t=Math.floor((Date.now()-liveSince)/1000);
  $('liveClock').textContent=[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(v=>String(v).padStart(2,'0')).join(':');
}
setInterval(tickClock,1000);
export function paceName(){ return sonioxWritesAll() ? 'Soniox segments' : ['','Pronto','Moderato','Lento'][+paceEl.value]; }

sxModelSel.addEventListener('change',()=>{ sxModelSel.dataset.want=sxModelSel.value; renderRecognizer(); saveSettings(); });
