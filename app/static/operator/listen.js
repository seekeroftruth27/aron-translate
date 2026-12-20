// Start and Stop: the microphone and its devices, and the audio stream to the server
// (/stt-stream), which stays open through a mute and reconnects by itself.
import {$, deviceSel, gainEl, levelEl, listenBtn, modelSel, mtDot, paceEl, statusEl, sxModelSel, ttsBox,
        ttsDot, ttsOutSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderStageModels, setDot, setStreamLight, sonioxWritesAll} from './lights.js';
import {caps} from './caps.js';
import {dirLabel} from './languages.js';
import {gatesInCharge, micHeldHere, micListen, translatingNow} from './mic.js';
import {renderStrip, saveSettings, settingsFilled} from './settings.js';
import {mdFeed, mdReset, pgFeed, pgReset} from './sensors.js';
import {vpFeed, vpReset} from './speaker.js';
import {engHere, resetSegCount, segCount} from './transcript.js';
import {clearLocal, localIssue, otherListening} from './health.js';
import {J, needsRecovery, optText, recoverSession} from './record.js';
import {resetAudioTickets, SINK_OK} from './player.js';

// The Recognizer menu: Soniox realtime models the server offers (caps.soniox_models).
// Measured 2026-11-03: validation/results/2026-11-03-soniox-v6/.
export const SX_MODEL_HELP={'stt-rt-v5':'Words on screen soonest.',
                            'stt-rt-v6':'Fewer mis-heard words and stray full stops; words reach the screen about 0.35 s later.'};
export function sxModel(){ return sxModelSel.value||caps.soniox_model||''; }
export function syncSxModelHelp(){ $('sxModelHelp').textContent=SX_MODEL_HELP[sxModelSel.value]||''; }
export function engineSocket(){ return !!(sonioxWS && sonioxWS.engine); }
// The audio socket's one message: {engine:true} as the server takes the stream, or why not.
function engineTook(ws,ev){
  let j; try{ j=JSON.parse(ev.data); }catch{ j=null; }
  if(!j || j.engine!==true){ if(j && j.error) sonioxWhy=String(j.error).slice(0,160); return false; }
  ws.engine=true; sonioxRetries=0; sonioxWhy='';
  if(statusEl.textContent.startsWith('No captions')) statusEl.textContent='';
  return true;
}

// Another page's stream took this one's place (the newest wins: aron/transcript.py): the server
// says {taken} and lets this socket go. This page stands down without telling the server to stop,
// which is that page's service now, and without reconnecting, which would take it back.
function tookOver(ws,ev){
  let j; try{ j=JSON.parse(ev.data); }catch{ return; }
  if(!j || !j.taken || ws!==sonioxWS || !listening) return;
  ws.onclose=null; sonioxWS=null;
  stopSonioxStream();
  listening=false; clearSonioxRetry();
  micListen(false);                                   // the server's Mic is the other page's: it takes no notice
  levelEl.style.width='0%'; setListenUI(false); setStreamLight('','Not listening');
  statusEl.textContent='Another Áron window took over the service.';
  log('warn','another Áron window took over the service: this one stopped listening');
  localIssue('taken','warn','Another Áron window took over the service',
    'This window stopped listening and plays no voice. Close it, or press Start here to take the service back.');
}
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
// Start/Stop and the header's Live clock. The button keeps one width in both
// states, so nothing beside it moves when it is pressed.
let liveSince=0;
export let ytStartGuess=0;   // when listening first started today: YouTube's default "stream started at"
function setListenUI(on){
  listenBtn.classList.toggle('on',on);
  $('listenTxt').textContent=on?'Stop':'Start'; $('listenLong').hidden=on;
  listenBtn.title=(on?'Stop listening':'Start listening')+' (Space)';
  liveSince=on?Date.now():0;
  if(on && !ytStartGuess) ytStartGuess=liveSince;
  $('onAir').classList.toggle('hide',!on); $('readyTag').classList.toggle('hide',on);
  // Stopped: the translator and voice lights go grey with Soniox's (a call still
  // in flight lights them again when it answers).
  if(!on){ setDot(mtDot,'','Idle'); setDot(ttsDot,'','Idle'); }
  tickClock(); renderStageModels();
}
function tickClock(){
  if(!liveSince) return;
  const t=Math.floor((Date.now()-liveSince)/1000);
  $('liveClock').textContent=[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(v=>String(v).padStart(2,'0')).join(':');
}
setInterval(tickClock,1000);
// Soniox translates only when something reads it: under "none, fast" and the Router its
// translation IS the caption. Otherwise it is not asked for (it costs extra). Nothing of it is ever
// shown provisionally.
export let listening=false, micStream=null;
export function paceName(){ return sonioxWritesAll() ? 'Soniox segments' : ['','Pronto','Moderato','Lento'][+paceEl.value]; }
function gainLin(){ return Math.pow(10, gainEl.value/20); }
const dbfs = rms => 20*Math.log10(rms+1e-9);
const dbPct = db => Math.max(0, Math.min(100, (db+60)/60*100));

// ---- device enumeration ---------------------------------------------------
export async function refreshDevices(){
  try{
    const devs=await navigator.mediaDevices.enumerateDevices();
    const mics=devs.filter(d=>d.kind==='audioinput');
    const want=deviceSel.value||deviceSel.dataset.want||'';
    deviceSel.innerHTML='<option value="">Default device</option>';
    mics.forEach((d,i)=>{
      const o=document.createElement('option');
      o.value=d.deviceId; o.textContent=d.label||('Input '+(i+1));
      deviceSel.appendChild(o);
    });
    if(want && mics.some(d=>d.deviceId===want)) deviceSel.value=want;
    // TTS output devices (setSinkId targets: USB interface, Dante Virtual
    // Soundcard, virtual cable, etc.). Same as inputs, labels appear only after
    // device access is granted (Start).
    if(SINK_OK){
      const outs=devs.filter(d=>d.kind==='audiooutput');
      const wantOut=ttsOutSel.value||ttsOutSel.dataset.want||'';
      ttsOutSel.innerHTML='<option value="">This window (default)</option>';
      outs.forEach((d,i)=>{
        const o=document.createElement('option');
        o.value=d.deviceId; o.textContent=d.label||('Output '+(i+1));
        ttsOutSel.appendChild(o);
      });
      if(wantOut && outs.some(d=>d.deviceId===wantOut)) ttsOutSel.value=wantOut;
    }
    renderStrip();
    settingsFilled('device','ttsOut');
  }catch(e){ /* enumeration needs permission; will retry after Start */ }
}
if(navigator.mediaDevices && navigator.mediaDevices.addEventListener)
  navigator.mediaDevices.addEventListener('devicechange',refreshDevices);
deviceSel.addEventListener('change',()=>{ saveSettings(); renderStrip(); if(listening) swapMic(); });
sxModelSel.addEventListener('change',()=>{ sxModelSel.dataset.want=sxModelSel.value; syncSxModelHelp(); saveSettings(); });

function openMic(id){
  return navigator.mediaDevices.getUserMedia({
    audio:{ deviceId:id?{exact:id}:undefined, channelCount:1,
            echoCancellation:false, noiseSuppression:false, autoGainControl:false }});
}
// Another input picked while listening takes the old one's place in the audio graph, and the
// service goes on (until 2026-12-15 it stopped and started again, and stayed stopped when the new
// input did not open). The newest pick wins; one that does not open leaves the old one listening.
let micId='', micAsk=0;                       // the input in use; the newest pick
async function swapMic(){
  const ask=++micAsk, id=deviceSel.value, ctx=sonioxCtx;
  if(id===micId) return;
  let got;
  try{ got=await openMic(id); }
  catch(err){
    if(ask!==micAsk || ctx!==sonioxCtx) return;
    localIssue('mic','warn','That input could not be opened: '+err.message,'The one before is still listening. Check that the new one is plugged in.');
    log('err','input not opened: '+err.message+'; the one before stays');
    deviceSel.value=micId; saveSettings(); renderStrip();
    return;
  }
  if(ask!==micAsk || ctx!==sonioxCtx || !ctx){ got.getTracks().forEach(t=>t.stop()); return; }   // another was picked, or Stop
  let src;
  try{ src=ctx.createMediaStreamSource(got); src.connect(sonioxNode); }
  catch(err){                                  // a browser may not take one of another sample rate: from the start, then
    got.getTracks().forEach(t=>t.stop());
    log('warn','input swap: '+err.message+'; starting again with it');
    stop(); start();
    return;
  }
  try{ sonioxSrc.disconnect(); }catch(e){}
  micStream.getTracks().forEach(t=>t.stop());
  micStream=got; sonioxSrc=src; micId=id;
  clearLocal('mic');
  log('info','input → '+(optText(deviceSel)||'Default device'));
}

let starting=false;
export async function start(){
  if(!caps.stt_stream){ statusEl.textContent='No Soniox key: add SONIOX_API_KEY to .env and restart.'; return; }
  if(listening || starting) return;              // once: a rejoin and a press of Start may meet
  starting=true;
  try{ return await startSonioxStream(); }finally{ starting=false; }
}

export function stop(){

  listening=false;
  micListen(false);
  clearSonioxRetry();
  const server=engineSocket();                       // its pipeline says how many itself
  if(sonioxWS||sonioxCtx) stopSonioxStream();         // streaming path teardown
  if(micStream){ micStream.getTracks().forEach(t=>t.stop()); micStream=null; }
  levelEl.style.width='0%';
  setListenUI(false);
  statusEl.textContent='';           // clear any error from the session just ended
  if(!server) log('info','stopped · '+segCount+' segment(s)');
  setStreamLight('','Not listening');
}

// ---- the audio stream to the server ---------------------------------------------
let sonioxWS=null, sonioxCtx=null, sonioxNode=null, sonioxSrc=null;
// The page sends the microphone, and only one message comes back on this socket: whether
// the server took it (engineTook). The server keeps Soniox's stream itself (aron/soniox.py),
// shuts it through a mute and keeps its last seconds for the reopen. The microphone, the
// AudioWorklet and the detectors run from Start to Stop, mute or not.
//
// While no socket is open (a retry) the newest PREROLL_MS of audio is kept here, and the next
// socket is sent it first. The server keeps what it was sent as long (aron/soniox.py Tape), so a
// new socket goes on from the last word captioned. No setting needs a new one (engineTell).
const PREROLL_MS=20000;
let preroll=[], prerollMs=0;
function prerollReset(){ preroll=[]; prerollMs=0; }

async function startSonioxStream(){
  try{
    const id=deviceSel.value;
    micStream=await openMic(id);
    micId=id;
  }catch(err){ statusEl.textContent='Mic error: '+err.message;
    localIssue('mic','error','The microphone could not be opened: '+err.message,
      'Check the input in Settings, that it is plugged in, and that this browser may use it.');
    return; }
  clearLocal('mic'); clearLocal('taken');
  await refreshDevices();
  // Continuous PCM tap via an AudioWorklet (pcm-tap.js; no resample -- we stream at the
  // context's native rate and tell Soniox what it is).
  try{
    const ctx=new (window.AudioContext||window.webkitAudioContext)();
    if(ctx.state==='suspended') await ctx.resume();
    await ctx.audioWorklet.addModule('/static/operator/pcm-tap.js');
    sonioxNode=new AudioWorkletNode(ctx,'pcm-tap');
    sonioxSrc=ctx.createMediaStreamSource(micStream);
    sonioxSrc.connect(sonioxNode);
    const sink=ctx.createGain(); sink.gain.value=0; sonioxNode.connect(sink).connect(ctx.destination); // pull graph, silent
    sonioxNode.port.onmessage=onPcmFrame;
    sonioxCtx=ctx;
  }catch(err){ statusEl.textContent='Audio init error: '+err.message; log('err','worklet '+err.message);
    if(micStream){ micStream.getTracks().forEach(t=>t.stop()); micStream=null; } return; }
  resetAudioTickets();   // last session's unfinished batches must not hold up this one
  resetSegCount();
  mdReset();         // detector state is per-session: a stale window would be the first seconds' reading
  pgReset();
  vpReset();
  gatesInCharge();

  prerollReset();          // last session's held audio is not this one's
  clearSonioxRetry(); sonioxRetries=0; sonioxWhy='';
  listening=true; setListenUI(true); micListen(true);
  connectSonioxSocket();
  log('info','listening · Soniox streaming · '
      +dirLabel());
  if(deviceSel.value!==micId) swapMic();              // another was picked while this one was opening
}

// The streaming socket. A drop (network blip, server restart) doesn't lose the
// mic/audio graph -- onPcmFrame already no-ops whenever sonioxWS isn't OPEN, so
// reconnecting is just standing up a new WebSocket. It keeps trying until the
// stream is back: there is no other recognizer to go to, and the light and the
// status line say why the captions stopped. The count starts again when the
// server has taken the stream (engineTook).
let sonioxRetries=0, sonioxRetryTimer=null, sonioxWhy='';
const SONIOX_RETRY_BASE_MS=1000, SONIOX_RETRY_MAX_MS=5000;   // 1, 2, 4, then every 5 s
function clearSonioxRetry(){ if(sonioxRetryTimer){ clearTimeout(sonioxRetryTimer); sonioxRetryTimer=null; } }
function streamHello(){
  return {client:chan.client, session:J.id, sample_rate:sonioxCtx.sampleRate};
}
// The page closes the stream, and why.
function stopMsg(why){ return JSON.stringify({type:'stop',why}); }
function connectSonioxSocket(){
  clearSonioxRetry();
  if(needsRecovery()){
    const ctx=sonioxCtx;
    const current=()=>listening && ctx===sonioxCtx;
    recoverSession().then(()=>{ if(current()) connectSonioxSocket(); },e=>{
      if(current()) scheduleSonioxRetry(e.message);
    });
    return;
  }
  let ws;
  try{
    const proto=location.protocol==='https:'?'wss':'ws';
    ws=new WebSocket(proto+'://'+location.host+'/stt-stream'); ws.binaryType='arraybuffer';
  }catch(err){ log('err','stream WS '+err.message); return scheduleSonioxRetry('WS create failed'); }
  sonioxWS=ws;
  ws.onopen=()=>{
    try{ ws.send(JSON.stringify(streamHello())); }catch(e){}
    log('info','Soniox stream open · '+sxModel()+' · '+sonioxCtx.sampleRate+'Hz · '
        +dirLabel());
    // What was heard while no socket was open goes first, back to back.
    try{ for(const fr of preroll) ws.send(fr.pcm.buffer); }catch(e){}
    if(sonioxRetries && preroll.length) log('info','replayed '+(prerollMs/1000).toFixed(1)+' s from before the reopen');
    prerollReset();
    if(!sonioxRetries) setStreamLight('live','Soniox streaming connected');
  };
  ws.onmessage=ev=>{ if(!ws.told){ ws.told=true; engineTook(ws,ev); } else tookOver(ws,ev); };   // whose stream it is; or {taken}
  ws.onerror=()=>{ if(sonioxWS===ws) log('err','Soniox stream socket error'); };   // one the page has closed is no error
  ws.onclose=()=>{ if(listening) scheduleSonioxRetry(sonioxWhy||'socket closed'); };
}

function scheduleSonioxRetry(why){
  if(!listening) return;                        // user already stopped; nothing to reconnect
  sonioxRetries++;
  const delay=Math.min(SONIOX_RETRY_MAX_MS, SONIOX_RETRY_BASE_MS*Math.pow(2,Math.min(sonioxRetries,4)-1));
  if(sonioxRetries<=3 || sonioxRetries%12===0)           // about one line a minute in a long outage
    log('warn','Soniox stream lost ('+why+') — reconnecting in '+(delay/1000)+' s (try '+sonioxRetries+')');
  statusEl.textContent='No captions: reconnecting to Soniox ('+why+')…';
  setStreamLight('reconnecting','Captions have stopped: '+why+'. Reconnecting to Soniox, try '+sonioxRetries);
  try{ if(sonioxWS){ sonioxWS.onclose=null; sonioxWS.onmessage=null; sonioxWS.onerror=null; sonioxWS.close(); } }catch(e){}
  sonioxWS=null;
  clearSonioxRetry();
  sonioxRetryTimer=setTimeout(()=>{ sonioxRetryTimer=null; if(listening) connectSonioxSocket(); }, delay);
}

function stopSonioxStream(){
  mdReset();
  if(sonioxWS){ try{ if(sonioxWS.readyState===1) sonioxWS.send(stopMsg('stop')); }catch(e){}
    try{ sonioxWS.onclose=null; sonioxWS.close(); }catch(e){} sonioxWS=null; }
  try{ if(sonioxNode){ sonioxNode.port.onmessage=null; sonioxNode.disconnect(); } }catch(e){}
  try{ if(sonioxSrc) sonioxSrc.disconnect(); }catch(e){}
  try{ if(sonioxCtx) sonioxCtx.close(); }catch(e){}
  sonioxNode=sonioxSrc=sonioxCtx=null;
  if(micStream){ micStream.getTracks().forEach(t=>t.stop()); micStream=null; }
}

function onPcmFrame(e){
  // The detector and the level meter both run whether or not the socket is open:
  // the microphone is live either way, a detector that went blind during a hold
  // could never end it, and a meter that froze would read as a hung app. Only
  // the SEND is conditional.
  const f=e.data, g=gainLin();
  mdFeed(f, sonioxCtx ? sonioxCtx.sampleRate : 48000);
  pgFeed(f, sonioxCtx ? sonioxCtx.sampleRate : 48000);
  vpFeed(f, sonioxCtx ? sonioxCtx.sampleRate : 48000);   // who is speaking (Voiceprint match)
  const held = micHeldHere();                       // muted here, the server not told: nothing goes
  const open = !held && !!sonioxWS && sonioxWS.readyState===1;
  // No socket open: still converted, into the pre-roll the next one gets first.
  const keep = !held && !open && listening;
  const pcm = (open || keep) ? new Int16Array(f.length) : null;
  let sum=0;
  for(let i=0;i<f.length;i++){
    let s=f[i]*g; if(s>1)s=1; else if(s<-1)s=-1;
    if(pcm) pcm[i]=(s<0 ? s*0x8000 : s*0x7FFF)|0;
    sum+=s*s;
  }
  if(keep){
    const ms=f.length*1000/(sonioxCtx?sonioxCtx.sampleRate:48000);
    preroll.push({pcm, ms, at:performance.now()}); prerollMs+=ms;
    while(preroll.length>1 && prerollMs-preroll[0].ms>=PREROLL_MS) prerollMs-=preroll.shift().ms;
  }else if(pcm){
    try{ sonioxWS.send(pcm.buffer); }catch(err){}
  }
  const p=dbPct(dbfs(Math.sqrt(sum/f.length)))/100;   // input-level meter (RMS), no speech-prob here
  levelEl.style.width=(p*100).toFixed(0)+'%';
  // Amber while the pipeline is held, so the bar itself says which mode it is in
  // and not merely that sound is arriving. Translucent by design: the mode text
  // sits on top of this fill in bright amber, and a solid one would swallow it.
  levelEl.style.background = !translatingNow() ? 'var(--meter-gated)'
                           : p>0.15 ? 'var(--meter-on)' : 'var(--meter-off)';
}
