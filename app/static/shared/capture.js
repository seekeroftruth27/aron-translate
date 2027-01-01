// The microphone, to the server's audio socket (/stt-stream). The stream stays open through a mute
// and comes back by itself: the server shuts Soniox's stream while the Mic is muted (aron/soniox.py),
// and its detectors hear the same audio (aron/sound.py), so it is sent from Start to Stop.
import {chan} from './chan.js';
import {clearLocal, instances, localIssue} from './health.js';
import {J, log, needsRecovery, recoverSession} from './record.js';

// What the page lends it. device(): the input picked, '' the browser's own. db(): the Gain. held():
// muted here, and the server does not know yet. about(): what the log says of the service.
// The rest are told: the inputs may be named now, or have changed (opened), listening began and
// ended, how loud it is (rms, twenty times a second), how the stream is (light), what the page
// should say of it ('' takes that back), and that a new input did not open, so the picker goes back
// to `id`.
export const page={device:()=>'', db:()=>0, held:()=>false, about:()=>'', opened:async()=>{}, began(){}, ended(){},
                   level(rms){}, light(state,text){}, say(text){}, back(id){}};

export let listening=false, micStream=null;
/** The service this page stopped last. The server may not have heard of it, if the link was away:
 *  it is not one to take up again. */
export let stopped='';
export function engineSocket(){ return !!(ws && ws.engine); }

// ---- a service whose page went away -----------------------------------------------------------
// The page's rejoin waits for this. A window loaded again in the middle of a service goes on with it
// at once: its tab remembers that it listened. So does one just opened, if it is the only one. Any
// other window leaves it REJOIN_MS to come back, and goes on with the service after that.
const LISTENED='ct_listening', NEW_MS=10000, REJOIN_MS=8000, LOOK_MS=500;
const listened=(()=>{ try{ return sessionStorage.getItem(LISTENED)==='1'; }catch{ return false; } })();
function remember(on){ try{ if(on) sessionStorage.setItem(LISTENED,'1'); else sessionStorage.removeItem(LISTENED); }catch{} }
const wait=ms=>new Promise(go=>setTimeout(go,ms));
export async function myTurn(){
  const opened=performance.now()<NEW_MS;
  if(opened && listened) return;
  await wait(LOOK_MS);                           // the server has counted this window in
  if(!opened || instances.pages!==1) await wait(REJOIN_MS-LOOK_MS);
}

export function openMic(id){
  return navigator.mediaDevices.getUserMedia({
    audio:{ deviceId:id?{exact:id}:undefined, channelCount:1,
            echoCancellation:false, noiseSuppression:false, autoGainControl:false }});
}
/** No input like the one asked for. */
export const absent=err=>err.name==='NotFoundError' || err.name==='OverconstrainedError';
const whyNot=err=>absent(err)?'it is not plugged in':err.message;
const drop=stream=>{ if(stream) stream.getTracks().forEach(t=>t.stop()); };
const track=()=>micStream?.getAudioTracks()[0], labelOf=t=>t?.label||'the default microphone';
/** The computer's own choice: none picked, or the browser's entries for it. */
const own=id=>!id || id==='default' || id==='communications';
/** Listening, and the microphone is gone. */
export const micGone=()=>listening && track()?.readyState==='ended';
// Unplugged: the browser ends its track and says no more, and the page heard silence until Stop and
// Start (until 2026-12-24). The one picked is waited for (devices.js); the computer's own is
// whichever it has now, and the light says which.
function watch(){
  const t=track(); if(!t) return;
  t.onended=async()=>{
    if(t!==track() || !listening) return;
    log('err','the input is gone: '+labelOf(t));
    if(own(micId)) localIssue('mic','error','The microphone was unplugged','Plug it in again: the service goes on with it by itself. Or pick another one.');
    await page.opened();
    swapMic();
  };
}

// ---- Start and Stop -------------------------------------------------------------------------
let ws=null, ctx=null, node=null, src=null;
let micId='', micAsk=0;                       // the input in use; the newest pick
let starting=false, noMic=false;               // the last Start found no such microphone
export async function start(){
  if(listening || starting) return;              // once: a rejoin and a press of Start may meet
  starting=true; stopped='';
  try{ await begin(); }finally{ starting=false; }
}
/** A scheduled start (docs/scheduled-start.md), with nobody there to press Start again: a microphone that is
 *  not plugged in, or whose mixer is not switched on yet, is waited for. go(): the page's own start. */
const ALONE_MS=2*3600000;
export async function startAlone(go){
  const until=Date.now()+ALONE_MS;
  for(let there=true;;there=await plugged()){
    if(there){ await go(); if(noMic) page.say(NOT_IN+'The service starts by itself once it is.'); }
    if(!noMic || listening) return;
    if(Date.now()>=until) return page.say(NOT_IN+AGAIN);
    await wait(AGAIN_MS);
  }
}
async function plugged(){                        // or it may be: a browser may not say which there are
  const id=page.device();
  try{ return (await navigator.mediaDevices.enumerateDevices()).some(d=>d.kind==='audioinput' && (own(id) || !d.deviceId || d.deviceId===id)); }
  catch{ return true; }
}
const NOT_IN='The microphone is not plugged in. ', AGAIN='Plug it in, or pick another one, and press Start again.';
async function begin(){
  noMic=false;
  try{
    micId=page.device();
    micStream=await openMic(micId);
    await page.opened();                         // the inputs have their names now: the one picked may be among them
    if(page.device()!==micId){ drop(micStream); micId=page.device(); micStream=await openMic(micId); }
  }catch(err){
    drop(micStream); micStream=null;
    noMic=absent(err);
    page.say(noMic?NOT_IN+AGAIN:'The microphone could not be opened: '+err.message+'.');
    if(micId && noMic) clearLocal('mic');  // the light says so already (devices.js)
    else localIssue('mic','error','The microphone could not be opened: '+whyNot(err),
      'Check which input is picked, that it is plugged in, and that this browser may use it.');
    page.opened();
    return; }
  clearLocal('mic'); clearLocal('taken');
  // Continuous PCM through an AudioWorklet (pcm-tap.js), not resampled: it goes at the context's
  // own rate, and the server is told what that is.
  try{
    const c=new (window.AudioContext||window.webkitAudioContext)();
    if(c.state==='suspended') await c.resume();
    await c.audioWorklet.addModule('/static/shared/pcm-tap.js');
    node=new AudioWorkletNode(c,'pcm-tap');
    src=c.createMediaStreamSource(micStream);
    src.connect(node);
    const sink=c.createGain(); sink.gain.value=0; node.connect(sink).connect(c.destination); // pull graph, silent
    node.port.onmessage=onFrame;
    ctx=c;
  }catch(err){ page.say('Audio init error: '+err.message); log('err','worklet '+err.message);
    drop(micStream); micStream=null; return; }
  preroll=[]; prerollMs=0;          // last session's held audio is not this one's
  noRetry(); retries=0; why='';
  listening=true; remember(true); watch();
  page.began();
  connect();
  log('info','listening · Soniox streaming · '+page.about());
  swapMic();                                        // another was picked while this one was opening, or it went
}
export function stop(){
  listening=false; remember(false); stopped=J.id||'';
  clearLocal('mic');
  page.ended('stop');
  noRetry();
  letGo();
}
// The microphone and the socket are let go; the server hears why.
function letGo(){
  if(ws){ try{ if(ws.readyState===1) ws.send(JSON.stringify({type:'stop',why:'stop'})); }catch(e){}
    try{ ws.onclose=null; ws.close(); }catch(e){} ws=null; }
  try{ if(node){ node.port.onmessage=null; node.disconnect(); } }catch(e){}
  try{ if(src) src.disconnect(); }catch(e){}
  try{ if(ctx) ctx.close(); }catch(e){}
  node=src=ctx=null;
  drop(micStream); micStream=null;
}
// Another input picked while listening takes the old one's place in the audio graph, and the
// service goes on (until 2026-12-15 it stopped and started again, and stayed stopped when the new
// input did not open). The newest pick wins; one that does not open leaves the old one listening.
// With the old one gone (watch) it is tried until one opens: the same again, once it is plugged in.
const AGAIN_MS=2000;
export async function swapMic(){
  const ask=++micAsk, id=page.device(), c=ctx, gone=micGone(), had=labelOf(track());
  if(!listening || (id===micId && !gone)) return;
  let got;
  try{ got=await openMic(id); }
  catch(err){
    if(ask!==micAsk || c!==ctx) return;
    if(micGone()){
      if(!absent(err)) localIssue('mic','error','The microphone could not be opened: '+err.message,'It is tried again until it opens. Or pick another one.');
      setTimeout(()=>{ if(c===ctx && ask===micAsk) swapMic(); },AGAIN_MS);
      return;
    }
    localIssue('mic','warn','That input could not be opened: '+whyNot(err),'The one before is still listening. Check that the new one is plugged in.');
    log('err','input not opened: '+whyNot(err)+'; the one before stays');
    page.back(micId);
    return;
  }
  if(ask!==micAsk || c!==ctx || !c) return drop(got);   // another was picked, or Stop
  let next;
  try{ next=c.createMediaStreamSource(got); next.connect(node); }
  catch(err){                                  // a browser may not take one of another sample rate: from the start, then
    drop(got);
    log('warn','input swap: '+err.message+'; starting again with it');
    stop(); start();
    return;
  }
  try{ src.disconnect(); }catch(e){}
  drop(micStream);
  micStream=got; src=next; micId=id; watch();
  const now=labelOf(track());
  clearLocal('mic');
  log('info','input → '+now);
  if(!gone) return;
  if(own(id) && now!==had) localIssue('mic','warn','The microphone was unplugged, and Áron listens to '+now+' now','If that is not the one to use, pick it.');
  page.opened();
}

// ---- the socket -----------------------------------------------------------------------------
// The page sends the microphone, and only one message comes back: whether the server took it (took).
//
// While no socket is open (a retry) the newest PREROLL_MS of audio is kept here, and the next
// socket is sent it first. The server keeps what it was sent as long (aron/soniox.py Tape), so a
// new socket goes on from the last word captioned.
//
// A drop (a network blip, a server restart) does not lose the microphone: onFrame sends nothing
// while no socket is open. It keeps trying until the stream is back: there is no other recognizer
// to go to, and the light and the page's status line say why the captions stopped. The count
// starts again when the server has taken the stream.
const PREROLL_MS=20000, RETRY_BASE_MS=1000, RETRY_MAX_MS=5000;      // 1, 2, 4, then every 5 s
let preroll=[], prerollMs=0;
let retries=0, retryTimer=null, why='';
function noRetry(){ if(retryTimer){ clearTimeout(retryTimer); retryTimer=null; } }
function hello(){ return {client:chan.client, session:J.id, sample_rate:ctx.sampleRate, gain:+page.db()}; }
function connect(){
  noRetry();
  if(needsRecovery()){
    const c=ctx, current=()=>listening && c===ctx;
    recoverSession().then(()=>{ if(current()) connect(); },e=>{ if(current()) retry(e.message); });
    return;
  }
  let s;
  try{
    s=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/stt-stream'); s.binaryType='arraybuffer';
  }catch(err){ log('err','stream WS '+err.message); return retry('WS create failed'); }
  ws=s;
  s.onopen=()=>{
    try{ s.send(JSON.stringify(hello())); s.gain=page.db(); }catch(e){}
    log('info','Soniox stream open · '+ctx.sampleRate+'Hz · '+page.about());
    // What was heard while no socket was open goes first, back to back.
    try{ for(const fr of preroll) s.send(fr.pcm.buffer); }catch(e){}
    if(retries && preroll.length) log('info','replayed '+(prerollMs/1000).toFixed(1)+' s from before the reopen');
    preroll=[]; prerollMs=0;
    if(!retries) page.light('live','Soniox streaming connected');
  };
  s.onmessage=ev=>{ if(!s.told){ s.told=true; took(s,ev); } else tookOver(s,ev); };   // whose stream it is; or {taken}
  s.onerror=()=>{ if(ws===s) log('err','Soniox stream socket error'); };   // one the page has closed is no error
  s.onclose=()=>{ if(listening) retry(why||'socket closed'); };
}
// {engine:true} as the server takes the stream, or why not.
function took(s,ev){
  let j; try{ j=JSON.parse(ev.data); }catch{ j=null; }
  if(!j || j.engine!==true){ if(j && j.error) why=String(j.error).slice(0,160); return; }
  s.engine=true; retries=0; why='';
  page.say('');
}
// Another page's stream took this one's place (the newest wins: aron/transcript.py): the server
// says {taken} and lets this socket go. This page stands down without telling the server to stop,
// which is that page's service now, and without reconnecting, which would take it back.
function tookOver(s,ev){
  let j; try{ j=JSON.parse(ev.data); }catch{ return; }
  if(!j || !j.taken || s!==ws || !listening) return;
  s.onclose=null; ws=null;
  letGo();
  listening=false; remember(false); noRetry();
  page.ended('taken');
  page.say('Another Áron window took over the service.');
  log('warn','another Áron window took over the service: this one stopped listening');
  localIssue('taken','warn','Another Áron window took over the service',
    'This window stopped listening and plays no voice. Close it, or press Start here to take the service back.');
}
function retry(reason){
  if(!listening) return;                        // user already stopped; nothing to reconnect
  retries++;
  const delay=Math.min(RETRY_MAX_MS, RETRY_BASE_MS*Math.pow(2,Math.min(retries,4)-1));
  if(retries<=3 || retries%12===0)           // about one line a minute in a long outage
    log('warn','Soniox stream lost ('+reason+') — reconnecting in '+(delay/1000)+' s (try '+retries+')');
  page.say('No captions: reconnecting to Soniox ('+reason+')…');
  page.light('reconnecting','Captions have stopped: '+reason+'. Reconnecting to Soniox, try '+retries);
  try{ if(ws){ ws.onclose=null; ws.onmessage=null; ws.onerror=null; ws.close(); } }catch(e){}
  ws=null;
  noRetry();
  retryTimer=setTimeout(()=>{ retryTimer=null; if(listening) connect(); }, delay);
}

// ---- a frame of the microphone's sound (pcm-tap.js) ------------------------------------------
function onFrame(e){
  // The level is told whether or not the socket is open: the microphone is live either way,
  // and a meter that froze would read as a hung app. Only the sending is conditional.
  const f=e.data, db=page.db(), g=Math.pow(10, db/20);
  const held=page.held();
  const open = !held && !!ws && ws.readyState===1;
  // No socket open: still converted, for the next one to be sent first.
  const keep = !held && !open && listening;
  const pcm = (open || keep) ? new Int16Array(f.length) : null;
  let sum=0;
  for(let i=0;i<f.length;i++){
    let s=f[i]*g; if(s>1)s=1; else if(s<-1)s=-1;
    if(pcm) pcm[i]=(s<0 ? s*0x8000 : s*0x7FFF)|0;
    sum+=s*s;
  }
  if(keep){
    const ms=f.length*1000/(ctx?ctx.sampleRate:48000);
    preroll.push({pcm, ms}); prerollMs+=ms;
    while(preroll.length>1 && prerollMs-preroll[0].ms>=PREROLL_MS) prerollMs-=preroll.shift().ms;
  }else if(pcm){
    try{
      if(ws.gain!==db){                // the server's detectors hear what came before the Gain
        ws.gain=db;
        ws.send(JSON.stringify({type:'gain', db:+db}));
      }
      ws.send(pcm.buffer);
    }catch(err){}
  }
  page.level(Math.sqrt(sum/f.length));
}
// A level as a share of the meter: -60 dB is empty, 0 dB full.
export const meter=rms=>Math.max(0, Math.min(1, (20*Math.log10(rms+1e-9)+60)/60));
