// Playing the voice: the server's audio on the channel (aron/voice.py), in the order the
// captions came, on one timeline with drift control; a clip a sentence where the browser
// cannot stream it.
import {delayEl, driftEl, exprTags, steadyBox, ttsDot, ttsOutSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {epochNow, noteLat} from './latency.js';
import {setDot} from './lights.js';
import {caps} from './caps.js';
import {listening} from './listen.js';
import {partsToClipURL, replayURLs} from './transcript.js';
import {jEvent} from './record.js';
import {ttsProvider} from './voice.js';
import {clearLocal, localIssue} from './health.js';

// Routing spoken audio to a chosen output device needs HTMLMediaElement.setSinkId
// (Chromium/Firefox, secure context only). Where unavailable, keep the default
// output and tell the operator why rather than silently doing nothing.
export const SINK_OK = ('setSinkId' in HTMLMediaElement.prototype) && window.isSecureContext;
if(!SINK_OK){
  ttsOutSel.disabled=true;
  ttsOutSel.title = window.isSecureContext
    ? 'This browser can\'t route audio to a specific device (needs setSinkId). Spoken audio uses the default output.'
    : 'Audio device routing needs a secure context — open the app via http://localhost (not the LAN IP). Spoken audio uses the default output.';
}
// Route one audio element to the selected output device before it plays. No-op
// for the default ('This window') or when setSinkId isn't available.
// The usual output ('') is routed to as well: picked again after another, it was left on the other
// until the page was loaded again (until 2026-12-24).
export function applySink(a){
  const id = SINK_OK ? ttsOutSel.value : '';
  if(!SINK_OK || id===(a.sinkId||'')) return Promise.resolve();
  return a.setSinkId(id).then(()=>clearLocal('voice.out'),e=>{
    log('warn','audio output route failed: '+(e&&e.message||e));
    localIssue('voice.out','warn','The voice cannot reach its output: '+(e&&e.message||e),
      'Check Settings › Voice › Output: the device may be unplugged or renamed.');
  });
}

// ---- the voice on the channel (aron/voice.py) ----------------------------------
// Each spoken caption is a `cap` here: its audio comes as voice.audio, in slices
// counted from 0, and voice.done ends it. A slice missed while the socket was away
// means the rest of that caption is left out, rather than played with a hole in it.
// CAP_WAIT_MS with nothing heard gives a caption up: whatever went wrong, it must not
// hold back every caption behind it.
const CAP_WAIT_MS=75000;
const CAPS=new Map();
// A caption's voice, heard on `ticket`; onEnd(clips, err) when it is over.
export function capOpen(cap,ticket,onEnd){
  const c={ticket,onEnd,next:0,cut:false,clips:[],parts:[],text:'',timer:0};
  CAPS.set(cap,c); capTouch(cap,c);
}
function capTouch(cap,c){ clearTimeout(c.timer); c.timer=setTimeout(()=>{ log('warn','voice: no answer for a caption, going on without it'); capEnd(cap,'no answer'); },CAP_WAIT_MS); }
function capEnd(cap,err){
  const c=CAPS.get(cap); if(!c) return;
  CAPS.delete(cap); clearTimeout(c.timer);
  closeAudioTicket(c.ticket);
  if(err){ log('warn','voice: '+err); setDot(ttsDot,'error',err); }
  c.onEnd(c.clips,err||'');
}
chan.on('voice.audio',m=>{
  const c=CAPS.get(m.cap); if(!c || c.cut) return;
  if(m.i!==c.next){ c.cut=true; log('warn','voice: part of a caption was missed'); return; }
  c.next++; capTouch(m.cap,c);
  if(m.ttfb_ms!=null){ noteLat('tts',m.ttfb_ms); noteLat('tts_queue',m.queue_ms||0); }
  audioSlice(c.ticket,m.data,m.last,m.text);
  if(m.text!=null) c.text=m.text;
  if(m.data) c.parts.push(b64Bytes(m.data));
  if(m.last&&c.parts.length){
    const u=partsToClipURL(c.parts); c.parts=[];
    if(u){ replayURLs.add(u); c.clips.push({u,text:c.text}); }
    c.text='';
  }
  setDot(ttsDot,'live','synthesizing');
});
chan.on('voice.done',m=>{
  // A clip the server left out: far behind him, and it mattered little (aron/tts.py _fit).
  for(const n of m.notes||[]) if(n&&n.left){
    log('info','voice: left out a sentence that mattered little, '+(+n.behind||0).toFixed(0)+' s behind him');
    jEvent('voice_left',{behind:n.behind,imp:n.imp});
  }
  capEnd(m.cap,m.err);
});
// The server restarted, or events were lost: what it no longer has will not come.
chan.on('snapshot:voice',d=>{ for(const cap of [...CAPS.keys()]) if(!d.open.includes(cap)) capEnd(cap,'the server lost it'); });

// ---- TTS playback with drift control ----------------------------------------
// Spoken English is necessarily longer than the pauses it must fit into, so
// under continuous speech playback drifts behind the live speaker. Tiered
// response, like a human interpreter (captions always keep the full text):
//   drift > RATE1_AT  -> play slightly faster (pitch-preserved)
//   drift > RATE2_AT  -> faster still
//   drift > RATE3_AT  -> faster again, a last try before the text is dropped
//   drift > DROP_AT   -> skip ahead to DROP_TO (jump toward live)
// (The clauses voice paces itself instead, and skips mid-audio only past NAT_SAFETY_Q:
// see "the natural room voice".)
//
// Every tier acts on the audio already in hand and nothing else. Playback lag
// is never reported upstream: the translator does not know or care how far
// behind the voice is (a ⏩ "condense" request used to ask it for a shorter
// spoken variant -- that was the one place a downstream stage steered the
// model, and it is gone). Text comes over the wall; this side copes with it.
//
// Audio arrives as a stream of encoded slices (voice.audio),
// not as finished clips: Soniox emits the first bytes of a sentence ~0.4s in and
// keeps generating at ~1.2x realtime, so waiting for a whole clip cost up to ~11
// seconds on a long sentence. Slices are appended to ONE MediaSource-backed
// <audio> element, which gives a continuous timeline -- sentences butt against
// each other with no gap and no per-clip element to spin up -- and keeps
// pitch-preserved playbackRate, so the ladder above is unchanged.
const RATE1_AT=4, RATE2_AT=10, RATE3_AT=16, DROP_AT=25, DROP_TO=12;
// Measured margin between generation and playback is thinnest right at the start
// (~+0.2s) and grows from there, so hold a beat before the first word rather
// than start on the very first slice and risk stuttering into it.
const JITTER_S=0.35;
// A service runs for hours; drop what has already been spoken so the buffer
// can't grow without bound.
const KEEP_BEHIND_S=30;
let curRate=1;
let dryAt=0;   // when the voice ran dry mid-sentence (see initAudioOut), else 0
export const AU={el:null,ms:null,sb:null,q:[],started:false,broken:false,mime:'audio/mpeg',
                 clipStart:true,tail:false,frame:null,padTimer:0};

function audioReady(){ return !!(AU.sb && AU.ms && AU.ms.readyState==='open' && !AU.broken); }
function bufEnd(){
  const b=AU.el&&AU.el.buffered;
  return (b&&b.length)?b.end(b.length-1):0;
}
// Seconds of translated speech generated but not yet spoken.
export function audioDrift(){
  if(fallbackMode) return fbDrift();
  if(!AU.el) return 0;
  return Math.max(0,bufEnd()-AU.el.currentTime);
}
// Each tier is a recovery rate, not just a speed: at 1.25x a backlog shrinks
// 0.25s per second spoken, so clawing back the 15s between RATE2_AT and DROP_AT
// takes a full minute of talking -- long enough that a fast speaker outruns it
// and the skip fires instead, losing the text. RATE3_AT buys 0.4s/s, which
// recovers that same backlog in ~38s. Pitch is preserved at every tier, so the
// cost is pace, not intelligibility.
function driftRate(d){ return d>RATE3_AT?1.4:d>RATE2_AT?1.25:d>RATE1_AT?1.1:1; }

// Build the single output element, at Start (resetAudioTickets) before there is anything to say: the
// browser opens no media in a window that is behind another, so a voice whose first sentence came then
// was never heard (until 2026-12-24). Done once: the sink is routed here rather
// than per clip, so switching to the Dante/USB output costs one setSinkId for
// the whole service instead of one per sentence.
function initAudioOut(){
  if(AU.el||fallbackMode) return;
  try{
    AU.el=new Audio(); AU.el.preservesPitch=true; AU.el.autoplay=false;
    AU.ms=new MediaSource();
    AU.el.src=URL.createObjectURL(AU.ms);
    AU.ms.addEventListener('sourceopen',()=>{
      try{
        AU.sb=AU.ms.addSourceBuffer(AU.mime);
        AU.sb.mode='sequence';
        AU.sb.addEventListener('updateend',()=>{ pumpAppend(); maybeStart(); });
        AU.sb.addEventListener('error',()=>audioFallback('SourceBuffer error'));
        pumpAppend();
      }catch(e){ audioFallback('addSourceBuffer: '+e.message); }
    },{once:true});
    AU.el.addEventListener('error',()=>audioFallback('audio element error'));
    // A glitch you can hear: the voice runs out of audio in the MIDDLE of a
    // sentence (its batch is still streaming), so the speaker stops until more
    // arrives. Running out between sentences, caught up with the speaker, is
    // ordinary silence and isn't logged. Kept in the session record (log and
    // a voice_dry event), so a service's glitches can be matched to their cause.
    AU.el.addEventListener('waiting',()=>{
      const slot=AUQ.held.get(AUQ.serving);
      dryAt=(listening&&slot&&!slot.done&&slot.fed)?performance.now():0;
    });
    AU.el.addEventListener('playing',()=>{
      if(!dryAt) return;
      const s=(performance.now()-dryAt)/1000; dryAt=0;
      if(s<0.15) return;
      jEvent('voice_dry',{s:+s.toFixed(2)});
      log('warn','voice ran dry mid-sentence for '+s.toFixed(1)+' s (waiting for ElevenLabs/Soniox audio)');
    });
    // Nothing here pauses the voice, but a media key does, a headset's button, or the browser's own
    // media controls: it goes on. Until 2026-12-24 it stayed silent for the rest of the service.
    AU.el.addEventListener('pause',()=>{
      if(!AU.started||AU.broken) return;
      log('info','the voice was paused from outside this page: it goes on');
      AU.started=false; setTimeout(maybeStart,200);
    });
    applySink(AU.el);
  }catch(e){ audioFallback('MediaSource init: '+e.message); }
}
// Re-route without tearing down the stream when the operator picks a different
// output mid-service.
export function rerouteAudioOut(){ if(AU.el) applySink(AU.el); }

function b64Bytes(b64){
  const bin=atob(b64), u=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) u[i]=bin.charCodeAt(i);
  return u;
}
// One encoded slice from the server. `last` closes a sentence; it matters only
// to the fallback player, which needs whole clips.
// ---- batch ordering in front of the one timeline --------------------------
// The server now sends a batch's caption before its audio, so the next
// translation starts while this batch is still being spoken -- which means two
// or three responses are dribbling audio at once. They cannot go straight into
// the MediaSource: it is a single timeline, and appending slices as they arrive
// would interleave two translations into one voice mid-sentence. Serialising the
// requests is what used to prevent that, and it is exactly what we just stopped
// doing, so the ordering has to be kept here instead.
//
// Every batch takes a TICKET when it is dispatched. Its slices queue under that
// ticket, and only the oldest open ticket may append; when it closes, the next
// one drains whatever it has already collected and takes over. A batch that
// produces no audio at all (Speak off, empty translation, a failed call) must
// still close its ticket or everything behind it waits for ever -- which is why
// closeAudioTicket is called from a `finally` and never from a success path.
export const AUQ={next:0,serving:0,held:new Map(),timer:0,lastText:null,freeAt:0};
export function openAudioTicket(el,spokeMs){
  const t=AUQ.next++;
  AUQ.held.set(t,{slices:[],done:false,el:el||null,spokeMs:spokeMs||0});
  return t;
}
// The clauses voice (caps.el_voice_mode, server voice_clauses): the server cuts
// the voice into clips at full stops and returns each clip on the ticket of the
// caption it began with. A whole sentence plays as soon as the voice is free; a
// sentence still unfinished voice_delay_s after its first word is cut at a comma
// and starts then (up to NAT_EARLY sooner, in a pause of his). It catches up in
// his pauses, not by speed: see "the natural room voice" below.
export let clauseRate=1;
export function clauseMode(){
  const p=ttsProvider();
  return p==='soniox' ? caps.sx_voice_mode==='clauses' : p==='elevenlabs' && caps.el_voice_mode==='clauses';
}
// Seconds of speech queued and not yet heard: appended, about to be, and (in the
// clauses voice) held for its moment. mp3 at 128 kb/s, so 16 kB a second.
export function queuedAudioS(){
  let b=0; for(const q of AU.q) b+=q.buf.length;
  return audioDrift()+b/16000;
}
export function heldAudioS(){
  let b=0;
  for(const [t,slot] of AUQ.held){ if(!slot.fed) for(const s of slot.slices) b+=(s[0]?s[0].length*0.75:0); }
  return b/16000;
}
export function voiceLag(){ return clauseMode()&&!fallbackMode ? queuedAudioS()+heldAudioS() : audioDrift(); }
// How far behind him the clauses voice sits: Settings › Voice › Sentence wait
// (6-12 s; the server's CT_VOICE_DELAY_S until it is moved). With Expression tags
// on, at least STYLED_MIN_S, so each clip has time to be styled before its moment
// (Haiku: 1.8-2.5 s a clip), plus any CT_VOICE_STYLE_S.
export const STYLED_MIN_S=8;
export function voiceStyled(){ return !!(exprTags&&exprTags.checked&&(caps.voice_director||'off')!=='off'); }
export function voiceDelayS(){
  const base=delayEl&&delayEl.dataset.saved ? +delayEl.value : (caps.voice_delay_s??12);
  return voiceStyled() ? Math.max(base,STYLED_MIN_S)+(caps.voice_style_s??0) : base;
}
// ---- the natural room voice (2026-11-22) --------------------------------------
// The clauses voice used his pauses badly and its speed a lot. A sentence it was
// late for started on the last one's final sound, and its pace (one pace rising
// with how late sentences started, 1-1.3x, 1.4x in a pile-up) seldom came back to
// 1x: replayed with the real clips of 2026-11-22, 70 of its 78 minutes were sped
// up and 403 of the 427 sentences it started late were glued to the one before.
// By the same replay over four services (validation/scripts/voice_natural_sim.py),
// this reads 27 of 288 minutes faster than 1x, none past 1.1x, and glues 9
// sentences instead of 1,297, a few seconds further behind him at the 90th
// percentile (15-19 s at a 12 s delay; 33 s on the fastest service).
//   - A clip that ends a sentence starts a natural gap after the voice falls quiet:
//     NAT_SENT_GAP after a full stop, NAT_MIN_GAP once over NAT_SOFT s behind (the
//     clip's own edge silence comes on top). It does not wait for its moment: the
//     sentence is whole, so waiting gains nothing (2026-11-23; it used to wait for
//     its moment less NAT_EARLY, his first word + the delay - 4 s).
//   - A piece cut before its full stop (at a comma once its moment came, or at a
//     pause) starts at the later of that gap and its moment less NAT_EARLY. The
//     delay is the longest a sentence waits for its full stop, counted from its
//     own first word.
//   - A clip carrying on the sentence just spoken (cut at a comma, here within
//     FOLLOW_MS of the voice falling silent) follows after NAT_CLAUSE_GAP.
//   - The gap is silence put into the timeline in front of the clip (slot.lead,
//     made by mp3Silence in drainAudioTickets), so the voice never runs dry in it
//     and never stops mid-word (armPad). A longer wait than NAT_HOLD_OVER is a
//     hold: the clip waits, re-checked at least every second.
//   - Under NAT_SOFT s behind it reads at 1x and catches up in his pauses. Past
//     that the pace rises toward NAT_CAP (1.1x) at NAT_HARD, and only past
//     NAT_FAR toward NAT_MAX (1.2x) at NAT_FAR2, at most NAT_STEP a sentence, set
//     where a sentence begins. Above NAT_CAP it comes back once under NAT_FAR; to
//     1x only under NAT_SOFT/2, a step a sentence. 1.1x is a soft limit, 1.2x the
//     hard one (2026-12-07). Since then the server may also say a long clip shorter
//     once it would start 6 s behind, and leave out one that matters little past
//     12 s (Settings › Voice › When behind; scripts/voice_shorten.py), so 1.2x comes
//     by 18 s, not 26. The numbers below are with "Say it shorter".
//     Sunday evening 2026-12-06's fast English guest (needs 1.31x): 90% of
//     sentences within 24 s of his first word (37 s before), 4% of the speech left
//     out (9%, 5 sentences that carried the sermon), past 1.1x a fifth of the time
//     (four fifths). The pace alone, on the seven services of voice_services.json:
//     past 1.1x 3% of the time (1%), over 20 s 3.5% (4.8%); on 2026-11-29's evening
//     90% within 22 s (24 s), past 1.1x 10% (2%).
//     (validation/results/2026-12-07-fast-speaker, 2026-12-01-voice-pace)
//   - Past NAT_DROP_LATE s behind a whole sentence is left out, with the rest of
//     it, never the middle of one; a piece carrying on a sentence only past
//     NAT_DROP_LATE + NAT_PIECE_EXTRA. The clauses voice keeps applyDrift's
//     mid-audio skip only past NAT_SAFETY_Q s queued.
const FOLLOW_MS=1500, SENT_END=/[.!?…。！？]["'’”“»」)\]]*\s*$/;
const NAT_SENT_GAP=0.3, NAT_MIN_GAP=0.2, NAT_CLAUSE_GAP=0.08, NAT_EARLY=4, NAT_HOLD_OVER=1.5,
      NAT_SOFT=6, NAT_HARD=10, NAT_CAP=1.1, NAT_FAR=12, NAT_FAR2=18, NAT_MAX=1.2, NAT_STEP=0.02,
      NAT_DROP_LATE=30, NAT_PIECE_EXTRA=10, NAT_SAFETY_Q=45;
export let natPace=1, natDropping=false, paceAt=[];
// True while a ticket's first slice must wait; false to feed it (slot.lead: seconds
// of silence in front of it) or leave it out (slot.drop).
export function holdTicket(slot){
  if(!clauseMode()||fallbackMode||!slot.spokeMs) return false;
  if(natDropping) return natDrop(slot,null);
  const now=epochNow();
  const cont=AUQ.lastText!=null&&!SENT_END.test(AUQ.lastText)&&now<AUQ.freeAt+FOLLOW_MS;
  const quietAt=now+queuedAudioS()/Math.max(1,curRate)*1000;      // when the voice falls silent
  const due=slot.spokeMs+voiceDelayS()*1000;
  const gap=cont?NAT_CLAUSE_GAP:(quietAt-due>NAT_SOFT*1000?NAT_MIN_GAP:NAT_SENT_GAP);
  // A finished sentence has nothing to wait for: it goes once the voice is quiet,
  // and the next sentence's moment counts from its own first word (2026-11-23).
  // Steady delay (2026-11-29): every sentence waits for its moment, with no
  // NAT_EARLY, so the voice keeps the Sentence wait in hand. Read straight away, it
  // ran close behind him and then fell silent for as long as the next long
  // sentence took to come; held to one delay, those waits become his own pauses
  // (validation/scripts/voice_natural_sim.py, player `even`). A piece carrying on
  // the sentence just spoken still follows straight on.
  const whole=slot.text!=null&&SENT_END.test(slot.text);
  const steady=steadyBox.checked;
  const start=(cont||(whole&&!steady))?quietAt+gap*1000:Math.max(quietAt+gap*1000,due-(steady?0:NAT_EARLY)*1000);
  const lead=(start-quietAt)/1000;
  if(lead>NAT_HOLD_OVER){
    if(!AUQ.timer) AUQ.timer=setTimeout(()=>{ AUQ.timer=0; drainAudioTickets(); },Math.min(1000,(lead-NAT_HOLD_OVER)*1000+20));
    return true;
  }
  const late=(start-due)/1000;
  if(late>NAT_DROP_LATE+(cont?NAT_PIECE_EXTRA:0)) return natDrop(slot,late);
  if(!cont){
    const want=late<=NAT_SOFT?1:late<=NAT_HARD?1+(NAT_CAP-1)*(late-NAT_SOFT)/(NAT_HARD-NAT_SOFT)
              :late<=NAT_FAR?NAT_CAP:NAT_CAP+(NAT_MAX-NAT_CAP)*Math.min(1,(late-NAT_FAR)/(NAT_FAR2-NAT_FAR));
    if(want>natPace+1e-9) natPace=Math.min(want,natPace+NAT_STEP);
    else if(natPace>NAT_CAP+1e-9&&late<NAT_FAR) natPace=Math.max(NAT_CAP,natPace-NAT_STEP);
    else if(late<=NAT_SOFT/2) natPace=Math.max(1,natPace-NAT_STEP);
    natPace=+(Math.round(natPace/NAT_STEP)*NAT_STEP).toFixed(2);
    schedulePace(natPace);
  }
  slot.lead=lead>0.001?lead:0;
  return false;
}
// Leave a clip out: a sentence started too late (`late` s behind), or the rest of
// one that was. The pieces after it carry on its sentence until one ends it, so
// they go too (a clip whose words are unknown ends the run, rather than risk it).
function natDrop(slot,late){
  slot.drop=true;
  natDropping=slot.text!=null&&!SENT_END.test(slot.text);
  if(late!=null){
    log('warn','voice: left out a sentence, '+late.toFixed(0)+' s behind him');
    jEvent('voice_drop',{behind:+late.toFixed(1)});
  }
  return false;
}
// The new pace starts with the sentence: when what is queued ahead of it has
// been heard (applyDrift, on a timer for that moment), not in the middle of the
// sentence still playing. Each sentence keeps its own switch, in order: a single
// one, moved on by every sentence queued behind it, put the faster pace off for
// as long as he kept talking (2026-11-29: 20 sentences left out, none sped up).
export function schedulePace(rate){
  const ahead=queuedAudioS();
  if(!AU.el||ahead<0.05){ paceAt=[]; clauseRate=rate; return; }
  paceAt.push({t:AU.el.currentTime+ahead,rate:rate});
  setTimeout(applyDrift,ahead/Math.max(1,curRate)*1000+20);
}
export function audioSlice(ticket,b64,last,text){
  const slot=AUQ.held.get(ticket);
  if(!slot) return;                      // ticket already closed and drained
  if(text!=null) slot.text=text;         // the clip's words, on its first slice
  slot.slices.push([b64,last]);
  drainAudioTickets();
}
export function closeAudioTicket(ticket){
  const slot=AUQ.held.get(ticket);
  if(slot) slot.done=true;
  drainAudioTickets();
}
function drainAudioTickets(){
  for(;;){
    const slot=AUQ.held.get(AUQ.serving);
    if(!slot) return;                    // nothing dispatched yet at this number
    if(slot.slices.length&&!slot.fed&&!slot.drop&&holdTicket(slot)) return;   // clauses: not its moment yet
    if(slot.drop) slot.slices.length=0;  // left out (natDrop): its audio, as it comes, too
    else{
      if(slot.lead&&!slot.fed&&slot.slices.length) natGap(slot);
      while(slot.slices.length){ const s=slot.slices.shift(); slot.fed=true; enqueueAudio(s[0],s[1],slot.el); }
    }
    if(slot.fed){                        // when the voice will have said what it has
      if(slot.text!=null) AUQ.lastText=slot.text;
      AUQ.freeAt=epochNow()+queuedAudioS()/Math.max(1,curRate)*1000;
    }
    if(!slot.done) return;               // still streaming -- hold the line
    AUQ.held.delete(AUQ.serving); AUQ.serving++;
  }
}
// The pause in front of a clip, as silence shaped like the clip itself (its first
// frame, else the last clip's), so the timeline plays straight through it.
function natGap(slot){
  const b=slot.slices[0][0], f=(b&&mp3Frame(b64Bytes(b.slice(0,8192))))||AU.frame;
  if(f&&!fallbackMode&&!AU.broken) AU.q.push({buf:mp3Silence(f,slot.lead),el:null});
  slot.lead=0;
}
export function resetAudioTickets(){            // a new listening session starts clean
  // The numbers go on: audio still on its way for an old ticket must not land in a new one.
  AUQ.serving=AUQ.next; AUQ.held.clear(); AUQ.lastText=null; AUQ.freeAt=0;
  clauseRate=1; natPace=1; natDropping=false; paceAt=[];
  if(AUQ.timer){ clearTimeout(AUQ.timer); AUQ.timer=0; }
  clearSpeaking();
  initAudioOut();
}

// Where each batch's speech sits on the one timeline, so the marker can follow
// the loudspeaker rather than the arrival order. Filled in at APPEND time, not at
// arrival: appends are queued behind one another and reordered across batches, so
// the only moment we know where bytes will land is the moment we hand them over.
const SPANS=[];            // {t: seconds into the timeline, el: that batch's tgt cell}
let lastSpanEl=null, speakingEl=null, speakingCls='speaking';
// The playhead as of the previous housekeeping tick. Whether it MOVED is the
// only trustworthy "is the voice talking" signal here, and two more obvious ones
// are both wrong: `paused` is never set, because a MediaSource that runs out of
// data stalls rather than ending (endOfStream() is never called -- the stream is
// open for the whole service), and drift settles at a small non-zero value at a
// stall, because the element halts a fraction short of the last buffered sample.
// Both leave the mark stuck on the last line for ever.
let headT=-1;

export function enqueueAudio(b64,last,el){
  if(fallbackMode) return fbEnqueue(b64,last,el);
  initAudioOut();
  if(AU.broken) return fbEnqueue(b64,last,el);
  if(b64){
    const buf=b64Bytes(b64);
    if(AU.clipStart) AU.frame=mp3Frame(buf)||AU.frame;   // a clip's first bytes: its frame shape
    AU.clipStart=false;
    AU.q.push({buf,el:el||null});
  }
  if(b64||last) AU.tail=!!last;
  if(last) AU.clipStart=true;
  pumpAppend(); maybeStart(); applyDrift(); armPad();
}
// The voice running out at the end of a clip -- in the clauses voice at nearly
// every sentence, held for its moment -- does not stop at the clip's last sample:
// the element halts about 0.1-0.15 s short of it, waits there, and plays that
// remainder only once the next clip is appended, after the pause and glued to its
// first word. Soniox clips end on their last sound, so it was the end of a word:
// "hear… ts" (2026-11-22; Chromium 150 held back 123-139 ms of today's clips).
// So when what is buffered is about to run out with a finished clip at its end and
// nothing behind it, PAD_S of silence goes on after the clip, and it is the silence
// that waits. Only in the clauses voice, whose clips are separate encodings: the
// continuous stream's pieces carry on one encoding, and silence between them would
// break it.
const PAD_S=0.3, PAD_AHEAD_S=0.4;
function armPad(){
  if(AU.padTimer){ clearTimeout(AU.padTimer); AU.padTimer=0; }
  if(!AU.tail||!AU.frame||!clauseMode()) return;
  const left=queuedAudioS()-PAD_AHEAD_S;
  if(left<=0){ AU.tail=false; AU.q.push({buf:mp3Silence(AU.frame,PAD_S),el:null}); pumpAppend(); return; }
  AU.padTimer=setTimeout(()=>{ AU.padTimer=0; armPad(); },left/Math.max(1,curRate)*1000);
}
// The first Layer III frame in a clip's opening bytes (after any ID3 tag), as the
// shape of its silence: the same header with no CRC and no padding, then zeros,
// which every decoder plays as silence (recorder.py's _first_frame and silence).
const MP3_KBPS=[[0,32,40,48,56,64,80,96,112,128,160,192,224,256,320],[0,8,16,24,32,40,48,56,64,80,96,112,128,144,160]],
      MP3_RATES={3:[44100,48000,32000],2:[22050,24000,16000],0:[11025,12000,8000]};
export function mp3Frame(u){
  let i=0;
  if(u.length>=10&&u[0]===0x49&&u[1]===0x44&&u[2]===0x33)
    i=10+((u[6]&0x7F)<<21|(u[7]&0x7F)<<14|(u[8]&0x7F)<<7|(u[9]&0x7F));
  for(;i+4<=u.length;i++){
    if(u[i]!==0xFF||(u[i+1]&0xE0)!==0xE0) continue;
    const ver=(u[i+1]>>3)&3, layer=(u[i+1]>>1)&3, br=u[i+2]>>4, sr=(u[i+2]>>2)&3;
    if(ver===1||layer!==1||sr===3||br===0||br===15) continue;
    const samples=ver===3?1152:576, rate=MP3_RATES[ver][sr];
    return {header:Uint8Array.of(0xFF,u[i+1]|0x01,u[i+2]&0xFD,u[i+3]), s:samples/rate,
            bytes:Math.floor(samples/8*MP3_KBPS[ver===3?0:1][br]*1000/rate)};
  }
  return null;
}
export function mp3Silence(f,seconds){           // at least `seconds`, in whole frames
  const n=Math.max(1,Math.ceil(seconds/f.s-1e-9)), out=new Uint8Array(f.bytes*n);
  for(let k=0;k<n;k++) out.set(f.header,k*f.bytes);
  return out;
}
// Follow the playhead down the transcript. Called from the housekeeping tick
// rather than from `timeupdate`, so it keeps working while paused, in fallback
// mode, and when nothing is arriving.
function markSpeaking(){
  let el=null, cls='speaking';
  if(fallbackMode){
    if(fbPlaying) el=fbCurEl;
    else if(fbLastEl&&audioLive()){ el=fbLastEl; cls='spoken'; }
  }
  // Audio queued before Stop keeps playing and keeps the mark, which is right:
  // it is still coming out of the speaker. The mark comes off when that tail
  // runs out, not when Stop is pressed.
  else if(AU.el&&AU.started&&SPANS.length){
    const t=AU.el.currentTime;
    // Advanced since the last tick (500ms apart, so real playback moves ~0.5s;
    // 10ms is far below that and far above float noise) = being spoken now.
    // Otherwise the voice is sitting at the end of what it has: caught up.
    const moving=headT<0||t>headT+0.01;   // <0 = just started; assume it is
    headT=t;
    if(!moving) cls='spoken';
    // Spans are in timeline order, so the last one that has started is the one
    // being spoken. Searched backwards because that is almost always the tail.
    for(let i=SPANS.length-1;i>=0;i--){ if(SPANS[i].t<=t+0.02){ el=SPANS[i].el; break; } }
    // …and drop what is behind the eviction window, keeping the active span:
    // SPANS[1] starting before the cutoff means SPANS[0] is wholly behind it.
    const cut=t-KEEP_BEHIND_S;
    while(SPANS.length>1&&SPANS[1].t<=cut) SPANS.shift();
    // Caught up only counts while a service is still running behind the voice;
    // once it is not, the voice is not waiting for a sentence, it is done.
    if(cls==='spoken'&&!audioLive()) el=null;
  }
  if(el===speakingEl&&cls===speakingCls) return;
  // A cleared transcript leaves detached cells behind; removing a class from one
  // is harmless, which is why this needs no liveness check.
  if(speakingEl) speakingEl.classList.remove(speakingCls);
  speakingEl=el; speakingCls=cls;
  if(el) el.classList.add(cls);
}
// Is there still a service running behind the voice? Only then does "caught up"
// mean anything -- once listening has stopped and nothing is left in flight the
// voice is not waiting for a sentence, it is done, and the mark comes off.
function audioLive(){ return listening; }
export function clearSpeaking(){
  headT=-1;
  if(speakingEl) speakingEl.classList.remove(speakingCls);
  speakingEl=null; speakingCls='speaking'; lastSpanEl=null; SPANS.length=0;
  fbLastEl=null;
}
// SourceBuffer takes one append at a time; everything else waits its turn.
export function pumpAppend(){
  if(!audioReady()||AU.sb.updating||!AU.q.length) return;
  const item=AU.q.shift();
  // Everything appended so far ends here, so this is exactly where these bytes
  // are about to land. Read before the append and recorded only after it took,
  // so a rejected buffer does not leave a span pointing at silence.
  const at=bufEnd();
  try{
    AU.sb.appendBuffer(item.buf);
    if(item.el&&item.el!==lastSpanEl){ lastSpanEl=item.el; SPANS.push({t:at,el:item.el}); }
  }
  catch(e){
    // Buffer full: free what has been spoken and retry THIS slice once that removal
    // ends (updateend pumps again). It used to drop it and the next one too, a hole
    // mid-sentence. Only if nothing can be freed (all of it still unplayed) is the
    // slice let go, so the queue can't pile up behind it.
    if(e.name==='QuotaExceededError'){
      if(evictBehind(true)) AU.q.unshift(item);
      else log('warn','voice buffer full: dropped '+item.buf.length+' bytes of audio');
    }
    else audioFallback('appendBuffer: '+e.message);
  }
}
function maybeStart(){
  if(AU.started||!AU.el||AU.broken) return;
  if(bufEnd()<JITTER_S) return;
  AU.started=true;
  AU.el.play().then(()=>clearLocal('voice.play'),e=>{ AU.started=false; log('warn','audio play blocked: '+e.message);
    localIssue('voice.play','error','The voice cannot play: '+e.message,
      'Click anywhere on this page once (the browser holds sound back until then), or check the output in Settings.'); });
}
// Trim what has already been spoken. `hard` is the QuotaExceeded path, which
// must free space now rather than at the next tick.
function evictBehind(hard){   // true when a removal was started
  if(!audioReady()||AU.sb.updating) return false;
  const b=AU.el.buffered; if(!b.length) return false;
  const cut=AU.el.currentTime-(hard?5:KEEP_BEHIND_S);
  if(cut<=b.start(0)+1) return false;
  try{ AU.sb.remove(b.start(0),cut); return true; }catch(e){ return false; }
}
function applyDrift(){
  if(!AU.el||fallbackMode){ reflectDrift(); return; }
  const d=audioDrift();
  while(paceAt.length&&AU.el.currentTime>=paceAt[0].t-0.05) clauseRate=paceAt.shift().rate;
  const want=clauseMode() ? clauseRate : driftRate(d);   // the skip below still applies
  if(want!==curRate){
    // The speed-up is pitch-kept time-stretching, which can sound warbly; logged so a
    // glitch at the same moment can be told apart from a dropout.
    if(want>1||curRate>1) log('info','voice speed '+want+'× ('+d.toFixed(1)+' s behind)');
    if(want>curRate) jEvent('voice_rate',{rate:want,behind:+d.toFixed(1)});
    curRate=want; AU.el.playbackRate=want; AU.el.preservesPitch=true;
  }
  if(d>(clauseMode()?NAT_SAFETY_Q:DROP_AT)){   // hopeless backlog: jump toward live (clauses: natDrop first)
    const to=Math.max(0,bufEnd()-DROP_TO);
    const skipped=to-AU.el.currentTime;
    if(skipped>0.5){
      AU.el.currentTime=to;
      console.warn('TTS drift: skipped '+skipped.toFixed(1)+'s of queued audio');
      log('warn','TTS drift: skipped '+skipped.toFixed(1)+'s of queued audio');
      jEvent('voice_skip',{s:+skipped.toFixed(1)});
    }
  }
  reflectDrift();
}
// MediaSource unavailable or unhappy -> discrete-clip playback. Same audio, same
// drift ladder, just with a gap between sentences (what shipped before this).
export let fallbackMode=!('MediaSource' in window)||!MediaSource.isTypeSupported('audio/mpeg');
export function takeAudioMime(mime){
  if(mime) AU.mime=mime;
  if(!('MediaSource' in window)||!MediaSource.isTypeSupported(AU.mime)){
    if(!fallbackMode) log('warn','MediaSource can\'t play '+AU.mime+'; using per-sentence clips');
    fallbackMode=true;
  }
}
function audioFallback(why){
  if(fallbackMode&&AU.broken) return;
  AU.broken=true; fallbackMode=true;
  log('warn','streaming playback unavailable ('+why+'); using per-sentence clips');
  jEvent('voice_fallback',{why:String(why).slice(0,120)});
  try{ if(AU.el) AU.el.pause(); }catch(e){}
}
// ---- fallback: reassemble each sentence and play it as its own clip ----------
let fbParts=[], fbQueue=[], fbPlaying=false, fbEnd=0;
// The row whose clip is on the speaker now, and the row the parts arriving are
// being gathered for. Discrete clips make this exact -- no timeline to map.
let fbCurEl=null, fbPartsEl=null, fbLastEl=null;
function fbDrift(){
  let s=fbPlaying?Math.max(0,fbEnd-performance.now())/1000:0;
  for(const c of fbQueue) s+=c.dur;
  return s;
}
function fbEnqueue(b64,last,el){
  if(el) fbPartsEl=el;
  if(b64) fbParts.push(b64Bytes(b64));
  if(!last||!fbParts.length) return;
  const clipEl=fbPartsEl;
  const blob=new Blob(fbParts,{type:AU.mime}); fbParts=[];
  const url=URL.createObjectURL(blob);
  const probe=new Audio(url);
  probe.addEventListener('loadedmetadata',()=>{
    const dur=isFinite(probe.duration)?probe.duration:2;
    fbQueue.push({url,dur,el:clipEl});
    if(fbDrift()>DROP_AT){
      let dropped=0;
      while(fbQueue.length>1&&fbDrift()>DROP_TO){ const c=fbQueue.shift(); dropped+=c.dur; URL.revokeObjectURL(c.url); }
      log('warn','TTS drift: dropped '+dropped.toFixed(1)+'s of queued audio');
    }
    fbPump();
  },{once:true});
  probe.addEventListener('error',()=>URL.revokeObjectURL(url),{once:true});
}
function fbPump(){
  if(fbPlaying||!fbQueue.length){ reflectDrift(); return; }
  fbPlaying=true;
  const clip=fbQueue.shift();
  fbCurEl=clip.el||null; if(fbCurEl) fbLastEl=fbCurEl; markSpeaking();
  curRate=driftRate(fbDrift()+clip.dur);
  fbEnd=performance.now()+clip.dur/curRate*1000;
  const a=new Audio(clip.url);
  a.preservesPitch=true; a.playbackRate=curRate;
  a.onended=a.onerror=()=>{ URL.revokeObjectURL(clip.url); fbPlaying=false;
                            fbCurEl=null; fbPump(); markSpeaking(); };
  applySink(a).finally(()=>a.play().catch(()=>{ fbPlaying=false; fbPump(); }));
  reflectDrift();
}
function audioBusy(){ return fallbackMode ? (fbPlaying||fbQueue.length) : (AU.started&&audioDrift()>0.05); }
function reflectDrift(){
  const d=audioDrift();
  driftEl.textContent = d>1.5 ? '♪ +'+d.toFixed(0)+'s'+(curRate>1?' ×'+curRate:'') : '';
  driftEl.style.color = d>DROP_AT?'var(--danger-text)':d>RATE2_AT?'var(--warn)':'var(--text-2)';
}
// Far behind the speaker: on the light (health.js) until it has caught up.
const BEHIND_SAY_S=25, BEHIND_DONE_S=10;
setInterval(()=>{
  if(!fallbackMode){ evictBehind(false); if(AU.el) applyDrift(); }
  if(audioBusy()||driftEl.textContent) reflectDrift();
  markSpeaking();
  const d=audioDrift();
  if(d>BEHIND_SAY_S) localIssue('voice.behind','warn','The voice is far behind the speaker (over '+BEHIND_SAY_S+' s)',
    'It speeds up, and past 30 s leaves sentences out. A fast speaker does this; the Soniox voice keeps up better.');
  else if(d<BEHIND_DONE_S) clearLocal('voice.behind');
},500);
