// Start and Stop: the microphone and its devices, and the audio stream to the server
// (/stt-stream), which stays open through a mute and reconnects by itself.
import {$, deviceSel, gainEl, levelEl, listenBtn, modelSel, mtDot, paceEl, statusEl, sxModelSel, ttsBox,
        ttsDot, ttsOutSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderStageModels, routerOn, setDot, setStreamLight, sonioxWrites, sonioxWritesAll, sxCaption} from './lights.js';
import {caps} from './caps.js';
import {activeSrc, autoFlip, dirLabel, follows, homeLang, langs, sessionPair, several, sttHints} from './languages.js';
import {gatesInCharge, micHeldHere, micListen, translatingNow} from './mic.js';
import {renderStrip, saveSettings, selectedEars, settingsFilled} from './settings.js';
import {mdFeed, mdReset, pgFeed, pgReset} from './sensors.js';
import {vpFeed, vpReset} from './speaker.js';
import {castSeq, engHere, resetSegCount, segCount, seqCounter} from './transcript.js';
import {clearLocal, localIssue, otherListening} from './health.js';
import {J, jListen, optText} from './record.js';
import {projecting, webPublishing} from './outputs.js';
import {laneOut} from './lanes.js';
import {ttsParams} from './voice.js';
import {clauseMode, resetAudioTickets, SINK_OK, voiceDelayS} from './player.js';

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
export function sonioxTranslateWanted(){ return sxCaption(); }
// With three languages or more each has a stream of its own there (the server's, aron/pipeline/
// sxlane.py), and the page's stream is for the Original. It translates too, into a language that is not
// ticked, and nobody reads it: a stream that only hears does not hear the same. Soniox v6 left out what
// the room answers ("Da.", "Amin."), and captions had words the Original had not (2026-12-16). Nor does
// one that translates into the language being spoken: there is nothing for it to translate.
const ASIDE=['en','es','fr','de','it','pt'];                    // one more than can be ticked
function sonioxInto(){
  if(sonioxTranslateWanted()) return sessionPair()?'auto':langs[0];
  return several()&&sonioxWrites()?ASIDE.find(c=>!langs.includes(c)):null;
}
// ---- listening state -------------------------------------------------------
export let listening=false, micStream=null;

// ---- dispatch pace --------------------------------------------------------
// One bar, three stops, over the four numbers that actually decide how much
// text piles up before a unit is dispatched. They were separate constants (two
// of them not even exposed), but they are not independent: shipping shorter
// units only helps if the anti-fragment floor and the run-on cut come down
// with the silence, and a long endpoint silence is wasted when a 60-char
// run-on cut has already shipped the clause. Tuning one at a time mostly
// produced incoherent combinations, so they move together.
//   min    -- anti-fragment floor: shortest unit allowed out of sxCut.
//   comma  -- a run-on with no terminal punctuation ships at a clause mark
//             (, ; :) once it passes this length. The dominant knob for an
//             under-punctuating speaker: with no periods, NOTHING leaves until
//             this trips, so it sets the worst-case unit size.
//   clause -- the silence the speaker must have left after that clause mark
//             for it to be the cut point (sxBounds reads it off Soniox's token
//             times); with no such mark the last one is taken anyway once the
//             run-on passes twice `comma`.
//   pause  -- end-of-thought silence: both idle backstops in armSonioxIdle.
//             Until 2026-10-19 also Soniox's own endpoint; that is now pinned
//             at SX_ENDPOINT_MS, see there.
//   hold   -- how long the newest tentative word is held before a wet-ink cut
//             may include it. 0 at every stop: the translator irons over a
//             word Soniox later rewrites, and the sermon replay counted 7 / 4 /
//             0 such words in 40 minutes once a mark glued to a trailing digit
//             stopped counting as a boundary (sxBounds). Kept as a number
//             because the 700 ms it used to be cost 0.5 s per word.
//   runon  -- the backstop, in WORDS: a run-on with no mark at all is cut
//             anyway once it is this long. Everything above needs a mark from
//             Soniox, and for a speaker who never pauses Soniox stops
//             punctuating altogether (2026-09-20, a 110-word paragraph with
//             not one comma): with no mark nothing fires and the paragraph
//             sat until the speaker stopped. First set just above the longest
//             unit each stop produced on one sermon (26 / 29 / 39 words);
//             swept on 2026-09-24 against the chunk gold (validation/results/
//             2026-09-24-pace-caps): Moderato 32 -> 28 is identical on both
//             sermons (it never fires above 28), and Lento 42 -> 28 cuts
//             1.7 s off the median and 5.3 s off the p90 at the same clean
//             share; below 28 both lose clean share fast. The cut goes at the last
//             word the speaker paused after (Clause pause), else at exactly
//             this many words; the translator is told to expect fragments and
//             stitches them from the other side.
// The numbers are the 2026-09-18 sweep's (validation/results/
// 2026-09-18-cut-sweep-roman): a 40-minute Romanian sermon streamed to Soniox
// once per endpoint silence and every stop replayed on each. The one that
// matters most is `pause`: at 700 ms Soniox closes a sentence at every
// half-second breath and punctuates it, and those periods cannot be told from
// real ones by anything in the stream -- 13% of the old Pronto's cuts landed
// mid-thought; the same client numbers on a 1300 ms stream, 5%, for 0.2 s.
// Per-word median spoken -> handed to the translator, cuts judged mid-thought,
// words revised after being sent, in the sermon:
//   Pronto   2.8 s / 12% / 9   -- cuts at every paused breath; 40 three-word
//                                 units in 40 minutes; the speed stop
//   Moderato 3.5 s /  5% / 2
//   Lento    4.0 s /  2% / 1   -- the quality stop
// Veto (a period after a word no sentence ends on counts as a clause mark)
// and Hard (twice `comma`) were knobs for a day and measured flat; they are
// fixed below. validation/scripts/cut_sweep.py still varies all of it.
// words: the cut rule itself (clf0, the classifier beside sxCut) at this
// stop's word range -- `min` words before a piece may go, the bar falling by
// `decay` a word past `from`, and at `cap` words the best-scoring gap so far
// goes anyway. The Cut rule menu was folded in here on 2026-10-10: before, the
// classifier ran with fixed numbers and every stop cut the same pieces.
// Replayed on two Romanian test sermons
// (validation/results/2026-10-10-pace-words), median words / clean cuts /
// median-p90 s to the translator on the first:
//   Pronto   6 / 89.8% / 1.48-3.20   Moderato 9 / 89.3% / 2.04-4.08
//   Lento   13 / 89.7% / 2.57-5.08
// Hard caps at the edge of each range (9 / 12 / 17) hit the ranges 84-93% of
// the time but cut clean only 78-86%; these are the tightest that keep ~90%.
// The other fields are the Pace rule's, used only without the weights.
const PACE=[
  // Soniox: the Pace rule alone, no classifier -- Soniox's punctuation decides
  // (the old Pronto numbers). English sermon, hand-graded: 100% clean, 8 words,
  // 1.86 / 4.36 s, where the classifier's Pronto was 96.5% (98.8% with its
  // English guard), 7 words, 1.73 / 3.99 s. Romanian against the gold: 96.7%,
  // 7 words, 1.59 / 3.37 s (classifier Pronto 96.5%, 6, 1.45 / 3.16 s).
  // validation/results/2026-10-10-english-pace
  {name:'Soniox',   min:20, comma: 20, clause: 300, pause:1300, hold:0, runon:24, punct:true},
  {name:'Pronto',   min:20, comma: 20, clause: 300, pause:1300, hold:0, runon:24,   // every paused breath
   words:{min:3,  from:6,  decay:0,    cap:18}},                                     // ~3-7 words: clf0 as measured
  {name:'Moderato', min:25, comma: 60, clause: 900, pause:1300, hold:0, runon:28,   // short complete clauses (the default)
   words:{min:7,  from:10, decay:0.05, cap:16}},                                     // ~7-10 words
  {name:'Lento',    min:40, comma:100, clause:1200, pause:2200, hold:0, runon:28,   // whole sentences
   words:{min:10, from:14, decay:0.05, cap:21}},                                     // ~10-14 words
];
// Where Soniox's own segments make every caption the bar rests (settings.js syncCutLock), and what it
// was left on counts for nothing. With three languages or more one thing is still cut, the Original's
// rows: as Moderato cuts them. They used to follow the bar, so the page said "Pronto" under the Router
// while no caption did (2026-12-15).
const MODERATO=2;
function paceStop(){ return sonioxWritesAll() ? MODERATO : Math.max(0,Math.min(PACE.length-1, parseInt(paceEl.value,10)||0)); }
export function pace(){ return PACE[paceStop()]; }
export function paceName(){ return sonioxWritesAll() ? 'Soniox segments' : pace().name; }
function minUnitChars(){ return pace().min; }        // dispatch floor -- NOT the LID floor
// How long Soniox itself waits in a silence before it declares the utterance
// over (max_endpoint_delay_ms). When it does, it finalises the words with a
// full stop and capitalises the next one -- at a speaker's mid-phrase breath
// too ("Căutați pe Domnul, cât. Vreme se poate găsi", "avem cel mai. Puțin 10
// frați"), and every caption after that inherits the break: its translation,
// the translator's packet, the line already on the wall. It used to be the
// Pace's pause (1.3 s). On the 2026-10-18 service (validation/results/
// 2026-10-18-readability, same audio captured both ways) 3 s left ~5 of ~26
// such stops, with the translation arriving no later (p50 0.52 s), finals the
// same at the median (+0.1 s at p90), and the clf0 Pronto replay through this
// page's cut code no slower (per word 1.64 -> 1.56 s, 1.83 -> 1.80 s): the cut
// rule takes the idle backstop exactly as it took '<end>', so nothing waits on
// it. 3000 is also the server's ceiling. Off altogether was as clean but looped
// "Amin." sixty times through a prayer.
const SX_ENDPOINT_MS=3000;
function gainLin(){ return Math.pow(10, gainEl.value/20); }
// Soniox endpoint tuning, pinned. Both were knobs on the panel until 2026-09-17;
// endpoint_lab.py measured hurry 0 as the only setting safe for a Sunday (1 is
// ~100ms faster but 2026-09-15 showed a late <end> sweeping in the next verse's
// first word at 3, and the exemption written for it was reverted), and
// sensitivity measured flat. The server still takes both in the hello frame, so
// a future knob is a two-line change; the defaults are what ship.
function epAdjust(){ return 0; }
function epSensitivity(){ return 0; }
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
  if(listening) jListen(false);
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
  sxFirst=true; sxResumed=false; sxStartedAt=performance.now();
  prerollReset();          // last session's held audio is not this one's
  clearSonioxRetry(); sonioxRetries=0; sonioxWhy='';
  listening=true; setListenUI(true); jListen(true); micListen(true);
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
// What the server's pipeline has to know of a stream (aron/transcript.py): how this page has
// things, and whether it is the first since Start or comes after a mute.
let sxFirst=false, sxResumed=false, sxStartedAt=0, toldWas='', telling=null;
function engineState(){ return {langs, model:modelSel.value, router:routerOn(), auto_flip:autoFlip, min_chars:minUnitChars(), pace:paceStop(), ears:selectedEars(),
  voice:voiceState(), out:{web:!!webPublishing(), project:!!projecting(), ...laneOut()}}; }
// How this page would speak a caption: the server's voice takes the same (aron/transcript.py).
function voiceState(){
  const {voice_lag,...params}=ttsParams();
  return {on:!!(ttsBox.checked&&caps.tts), clauses:clauseMode(), delay_s:voiceDelayS(), params};
}
// How this page has things: what Soniox is to be told, and the server's pipeline.
// Both pair members go over as hints; the server switches language identification on for two of
// them, which bilingual mode needs (the direction engine reads per-token language). Under "none,
// fast" Soniox translates too: translate_to:'auto' means "in whichever direction you hear" (its
// two_way mode), and the one-way path names its single target (sonioxInto).
function pageSays(){
  return {hints:sttHints(), endpoint_ms:SX_ENDPOINT_MS, ep_adjust:epAdjust(), ep_sens:epSensitivity(), sx_model:sxModel(),
          translate_to:sonioxInto(), ears:selectedEars(), engine:engineState()};
}
// The first message of a stream: that, whose stream it is, and where this page stands.
function streamHello(){
  // source: the language spoken, where a hand set it. A Start begins at the first ticked, and with Auto
  // off nothing would set it right (2026-12-15: a Swap made before Start was undone by it).
  const now=pageSays(), engine={client:chan.client, session:J.id, first:sxFirst, resumed:sxResumed, seq:seqCounter, rows:J.rows.length,
    caps:castSeq, home:homeLang, ...(langs.length<2||follows()?{}:{source:activeSrc}), ...now.engine, ...(sxFirst?{ago:Math.round(performance.now()-sxStartedAt)}:{})};
  toldWas=JSON.stringify(now); sxFirst=sxResumed=false;
  return {sample_rate:sonioxCtx.sampleRate, ...now, engine};
}
// A setting changed: told on the stream, whatever it was, once for each press, as the press leaves
// things. The server finds out what it changes, and when: one that needs Soniox's streams opened
// anew waits for the gap after a sentence (aron/transcript.py _page_said). Until 2026-12-15 the page
// closed the stream and opened another, and the server never had the two together.
export function engineTell(){
  if(telling===null) telling=setTimeout(()=>{
    telling=null;
    const ws=sonioxWS; if(!toldWas || !ws || ws.readyState!==1) return;       // the next one's first message says it
    const now=JSON.stringify(pageSays());
    if(now!==toldWas){ toldWas=now; ws.send(JSON.stringify({type:'page', ...JSON.parse(now)})); }
  },0);
}
// The page closes the stream, and why.
function stopMsg(why){ return JSON.stringify({type:'stop',why}); }
function connectSonioxSocket(){
  clearSonioxRetry();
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
