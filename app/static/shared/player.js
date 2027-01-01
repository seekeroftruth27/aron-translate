// Playing the voice: the server's audio on the channel (aron/voice.py), in the order the
// captions came, on one timeline with drift control; a clip a sentence where the browser
// cannot stream it. Each output of this computer that a language is spoken on has a player of
// its own (makePlayer), with its own timeline, queue and pace: two languages are heard at once.
import {chan} from './chan.js';
import {listening} from './capture.js';
import {epochNow} from './clock.js';
import {clearLocal, localIssue} from './health.js';
import {jEvent, log} from './record.js';

// Routing spoken audio to a chosen output device needs HTMLMediaElement.setSinkId
// (Chromium/Firefox, secure context only). Where unavailable the default output plays, and the
// page says why (sinkWhy).
export const SINK_OK = ('setSinkId' in HTMLMediaElement.prototype) && window.isSecureContext;
export const sinkWhy = SINK_OK ? '' : window.isSecureContext
    ? 'This browser can\'t route audio to a specific device (needs setSinkId). Spoken audio uses the default output.'
    : 'Audio device routing needs a secure context — open the app via http://localhost (not the LAN IP). Spoken audio uses the default output.';
// A caption's clips, each a complete file, kept as Blob URLs for its Replay (Clear revokes them).
export const replayURLs=new Set();
function clipURL(parts){
  try{ return URL.createObjectURL(new Blob(parts,{type:mimeType})); }
  catch(e){ return null; }
}
function b64Bytes(b64){
  const bin=atob(b64), u=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++) u[i]=bin.charCodeAt(i);
  return u;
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
let mimeType='audio/mpeg';                        // the server's (takeAudioMime)
const players=[];

/** The voice on one output of this computer; its name there, '' for the computer's own choice. */
export function makePlayer(name=''){
const its=key=>name?key+'.'+name:key, at=name?' ('+name+')':'';      // on the light each output speaks for itself
// What the page lends it: what the server made of the settings (plan), whether the voice is on (on),
// whose it is, where there is another one (who), the output picked ('' this window's own) and its name
// while it is not plugged in (away), whether a caption's clips are kept for its Replay. It is told how
// the voice is (light), and twice a second how far back (drift).
const page={plan:()=>({}), on:()=>true, who:()=>'', output:()=>'', away:()=>'', replays:()=>false,
            light(state,text){}, drift(seconds,rate){}};

// Routes one audio element to the output picked, before it plays and whenever that changes. While the
// one picked is not plugged in, or cannot be reached, the voice is silent: from this computer's own
// loudspeaker, where it went until 2026-12-24, it could be heard in the room, and by the microphone.
// One at a time for an element, each by what is picked as its turn comes: the last one counts.
const routes=new WeakMap();
function applySink(a){
  const p=(routes.get(a)||Promise.resolve()).then(()=>route(a));
  routes.set(a,p);
  return p;
}
let refused='';                                  // why the output could not be reached, though it is plugged in
async function route(a){
  const away=page.away(), id=SINK_OK && !away?page.output():'';
  if(away) a.muted=true;
  try{
    if(id!==(a.sinkId||'')) await a.setSinkId(id);
    a.muted=!!away; refused='';
  }catch(e){
    const why=e&&e.message||String(e);
    if(why!==refused) log('warn','audio output route failed: '+why);
    a.muted=true; refused=why;
  }
}
function sayOutput(){                            // twice a second (below): the voice may be turned on or off
  const away=page.away();
  if(!page.on() || !(away||refused)) return clearLocal(its('voice.out'));
  localIssue(its('voice.out'),'error',(page.who()?page.who()+' is not heard':'The voice is silent')+': its output '+(away?'is not plugged in: '+away:'cannot be reached: '+refused),
    'Plug it in, and the voice goes on there by itself. Or pick another output in Settings.');
}
function playB64(b64,mime){ try{ const a=new Audio('data:'+(mime||AU.mime)+';base64,'+b64); applySink(a).finally(()=>a.play().catch(()=>{})); }catch{} }

// ---- the voice on the channel (aron/voice.py) ----------------------------------
// Each spoken caption is a `cap` here: its audio comes as voice.audio, in slices
// counted from 0, and voice.done ends it. A slice missed while the socket was away
// means the rest of that caption is left out, rather than played with a hole in it.
// CAP_WAIT_MS with nothing heard gives a caption up: whatever went wrong, it must not
// hold back every caption behind it.
const CAP_WAIT_MS=75000;
const CAPS=new Map();
// A caption's voice, heard on `ticket`; onEnd(clips, err) when it is over.
function capOpen(cap,ticket,onEnd){
  const c={ticket,onEnd,next:0,cut:false,clips:[],parts:[],text:'',timer:0}, slot=AUQ.held.get(ticket);
  if(slot) slot.cap=cap;
  CAPS.set(cap,c); capTouch(cap,c);
}
function capTouch(cap,c){ clearTimeout(c.timer); c.timer=setTimeout(()=>{ log('warn','voice: no answer for a caption, going on without it'); capEnd(cap,'no answer'); },CAP_WAIT_MS); }
function capEnd(cap,err){
  const c=CAPS.get(cap); if(!c) return;
  CAPS.delete(cap); clearTimeout(c.timer);
  closeAudioTicket(c.ticket);
  if(err){ log('warn','voice: '+err); page.light('error',err); }
  c.onEnd(c.clips,err||'');
}
chan.on('voice.audio',m=>{
  const c=CAPS.get(m.cap); if(!c || c.cut) return;
  if(m.i!==c.next){ c.cut=true; log('warn','voice: part of a caption was missed'); return; }
  c.next++; capTouch(m.cap,c);
  if(m.text!=null){                              // a clip begins: at which of the caption's characters, where the server says
    const el=AUQ.held.get(c.ticket)?.el;
    c.text=m.text; c.from=m.from||0; c.el=typeof el==='function' ? el(c.from) : el;
  }
  audioSlice(c.ticket,m.data,m.last,c.el);
  if(m.data && page.replays()) c.parts.push(b64Bytes(m.data));
  if(m.last&&c.parts.length){
    const u=clipURL(c.parts); c.parts=[];
    if(u){ replayURLs.add(u); c.clips.push({u,text:c.text,from:c.from||0}); }
    c.text='';
  }
  page.light('live','synthesizing');
});
chan.on('voice.done',m=>capEnd(m.cap,m.err));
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
// (The clauses voice's pace comes from the server, a sentence at a time, and it skips mid-audio
// only past policy().safety: see "whose turn it is".)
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
// The engine supplies the thresholds. Apply them against the local media clock.
const policy=()=>page.plan().playback||{};

// Measured margin between generation and playback is thinnest right at the start
// (~+0.2s) and grows from there, so hold a beat before the first word rather
// than start on the very first slice and risk stuttering into it.
const JITTER_S=0.35;
// A service runs for hours; drop what has already been spoken so the buffer
// can't grow without bound.
const KEEP_BEHIND_S=30;
let curRate=1;
let dryAt=0;   // when the voice ran dry mid-sentence (see initAudioOut), else 0
let unseen=false;   // it was said that the voice waits for this window to be seen
const AU={el:null,ms:null,sb:null,q:[],started:false,broken:false,mime:mimeType,
                 clipStart:true,tail:false,frame:null,padTimer:0};

function audioReady(){ return !!(AU.sb && AU.ms && AU.ms.readyState==='open' && !AU.broken); }
function bufEnd(){
  const b=AU.el&&AU.el.buffered;
  return (b&&b.length)?b.end(b.length-1):0;
}
// Seconds of translated speech generated but not yet spoken.
function audioDrift(){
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
function driftRate(d){
  let rate=1;
  for(const [after,v] of policy().rate_steps||[]) if(d>after) rate=v;
  return rate;
}

// Build the single output element. Done once: the sink is routed here rather
// than per clip, so switching to the Dante/USB output costs one setSinkId for
// the whole service instead of one per sentence. At Start, before there is
// anything to say: the browser opens no media in a window that is behind another,
// so a voice whose first sentence came then was never heard (until 2026-12-24).
// Once open, it plays there.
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
    // media controls: it goes on.
    AU.el.addEventListener('pause',()=>{
      if(!AU.started||AU.broken) return;
      log('info',PAUSED);
      AU.started=false; setTimeout(maybeStart,200);
    });
    applySink(AU.el);
  }catch(e){ audioFallback('MediaSource init: '+e.message); }
}
const PAUSED='the voice was paused from outside this page: it goes on';
// Re-route without tearing down the stream: another output is picked mid-service, or the devices
// have changed.
function rerouteAudioOut(){ for(const a of [AU.el,fbNow]) if(a) applySink(a); }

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
const AUQ={next:0,serving:0,held:new Map(),timer:0,asked:false,freeAt:0};   // freeAt: when the voice falls quiet
// el: what the marker goes to while the ticket's audio is said; or a function that gives it for a clip, by where in
// the caption that begins.
function openAudioTicket(el){
  const t=AUQ.next++;
  AUQ.held.set(t,{slices:[],done:false,el:el||null,cap:''});
  return t;
}
// The clauses voice (page.plan().voice.clauses): the server cuts the voice into clips at full
// stops, returns each clip on the ticket of the caption it began with, and says when the voice
// starts it (turn, below).
let clauseRate=1;
function clauseMode(){ return !!page.plan().voice?.clauses; }
// Seconds of speech queued and not yet heard: appended, about to be, and (in the
// clauses voice) held for its moment. mp3 at 128 kb/s, so 16 kB a second.
function queuedAudioS(){
  let b=0; for(const q of AU.q) b+=q.buf.length;
  return audioDrift()+b/16000;
}
function heldAudioS(){
  let b=0;
  for(const [t,slot] of AUQ.held){ if(!slot.fed) for(const s of slot.slices) b+=(s[0]?s[0].length*0.75:0); }
  return b/16000;
}
// ---- whose turn it is (aron/pace.py) --------------------------------------------
// When the voice says each caption, how fast it reads, and which it leaves out: the server
// decides. As the voice comes to a caption this page asks (voice.next), with what only it can
// know: how much is still to say, at what speed, and how long it has been quiet. The answer
// (voice.turn): say it after `lead` s of silence, a new sentence at `pace`; `wait` and ask again;
// or `drop` it. With the link down, or no answer in TURN_MS, it is said after a short gap.
const TURN_MS=1000, PLAIN_GAP=0.3;
let paceAt=[];
function turn(slot){                            // true while the caption waits
  if(!clauseMode()||fallbackMode||!slot.cap) return false;
  if(!chan.live){ clearTimeout(AUQ.timer); AUQ.timer=0; AUQ.asked=false; slot.lead=PLAIN_GAP; return false; }
  if(AUQ.timer) return true;                    // asked already, or told to wait
  chan.sensor('voice.next',{cap:slot.cap, queued_s:+queuedAudioS().toFixed(3), rate:curRate,
                            quiet_s:+Math.min(60,Math.max(0,epochNow()-AUQ.freeAt)/1000).toFixed(3)});
  AUQ.asked=true;
  AUQ.timer=setTimeout(()=>{ log('warn','voice: no word on when to say a sentence, said at once'); take(slot,{lead:PLAIN_GAP}); },TURN_MS);
  return true;
}
function take(slot,m){
  clearTimeout(AUQ.timer); AUQ.timer=0; AUQ.asked=false;
  if(m.wait>0) AUQ.timer=setTimeout(()=>{ AUQ.timer=0; drainAudioTickets(); },m.wait*1000);
  else{
    slot.told=true; slot.drop=!!m.drop; slot.lead=m.lead||0;
    if(m.pace) schedulePace(m.pace);
  }
  drainAudioTickets(); armPad();
}
chan.on('voice.turn',m=>{
  const slot=AUQ.held.get(AUQ.serving);
  if(slot&&slot.cap===m.cap&&!slot.told&&!slot.fed) take(slot,m);
});
// The new pace starts with the sentence: when what is queued ahead of it has
// been heard (applyDrift, on a timer for that moment), not in the middle of the
// sentence still playing. Each sentence keeps its own switch, in order: a single
// one, moved on by every sentence queued behind it, put the faster pace off for
// as long as he kept talking (2026-11-29: 20 sentences left out, none sped up).
function schedulePace(rate){
  const ahead=queuedAudioS();
  if(!AU.el||ahead<0.05){ paceAt=[]; clauseRate=rate; return; }
  paceAt.push({t:AU.el.currentTime+ahead,rate:rate});
  setTimeout(applyDrift,ahead/Math.max(1,curRate)*1000+20);
}
function audioSlice(ticket,b64,last,el){
  const slot=AUQ.held.get(ticket);
  if(!slot) return;                      // ticket already closed and drained
  slot.slices.push([b64,last,el===undefined && typeof slot.el!=='function' ? slot.el : el]);
  drainAudioTickets();
}
function closeAudioTicket(ticket){
  const slot=AUQ.held.get(ticket);
  if(slot) slot.done=true;
  drainAudioTickets();
}
function drainAudioTickets(){
  for(;;){
    const slot=AUQ.held.get(AUQ.serving);
    if(!slot) return;                    // nothing dispatched yet at this number
    if(slot.slices.length&&!slot.fed&&!slot.told&&turn(slot)) return;   // clauses: not its moment yet
    if(slot.drop) slot.slices.length=0;  // left out: its audio, as it comes, too
    else{
      if(slot.lead&&!slot.fed&&slot.slices.length) natGap(slot);
      while(slot.slices.length){ const s=slot.slices.shift(); slot.fed=true; enqueueAudio(s[0],s[1],s[2]); }
    }
    if(slot.fed) AUQ.freeAt=epochNow()+queuedAudioS()/Math.max(1,curRate)*1000;   // when it will have said it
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
function resetAudioTickets(){            // a new listening session starts clean
  // The numbers go on: audio still on its way for an old ticket must not land in a new one.
  AUQ.serving=AUQ.next; AUQ.held.clear(); AUQ.freeAt=0;
  clauseRate=1; paceAt=[]; AUQ.asked=false;
  if(AUQ.timer){ clearTimeout(AUQ.timer); AUQ.timer=0; }
  fbParts=[];
  clearSpeaking();
  initAudioOut();
}

/** Another window has the service, and its voice: what is left to say here is not said over it. */
function hush(){
  resetAudioTickets();
  AU.q.length=0; AU.tail=false;
  if(AU.started) AU.el.currentTime=bufEnd();
  for(const c of fbQueue) URL.revokeObjectURL(c.url);
  fbQueue=[]; if(fbNow) fbOver(fbNow);
  for(const k of ['voice.play','voice.behind']) clearLocal(its(k));         // nothing is left to be said of it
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

function enqueueAudio(b64,last,el){
  if(fallbackMode) return fbEnqueue(b64,last,el);
  initAudioOut();
  if(AU.broken) return fbEnqueue(b64,last,el);
  if(b64){
    const buf=b64Bytes(b64);
    if(AU.clipStart){
      AU.frame=mp3Frame(buf)||AU.frame;          // a clip's first bytes: its frame shape
      if(AU.el.muted) rerouteAudioOut();         // its output may be back
      if(AU.ms.readyState==='closed' && document.hidden && !unseen){
        unseen=true; log('warn','the voice waits until this window has been in front once: the browser opens no sound in one that is hidden');
      }
    }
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
  if(left<=0&&AUQ.asked) return;                // a clip may be about to follow it (take comes back here)
  if(left<=0){ AU.tail=false; AU.q.push({buf:mp3Silence(AU.frame,PAD_S),el:null}); pumpAppend(); return; }
  AU.padTimer=setTimeout(()=>{ AU.padTimer=0; armPad(); },left/Math.max(1,curRate)*1000);
}
// Follow the playhead down the transcript. Called from the housekeeping tick
// rather than from `timeupdate`, so it keeps working while paused, in fallback
// mode, and when nothing is arriving.
function markSpeaking(){
  let el=null, cls='speaking';
  if(fallbackMode){
    if(fbNow) el=fbCurEl;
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
function clearSpeaking(){
  headT=-1;
  if(speakingEl) speakingEl.classList.remove(speakingCls);
  speakingEl=null; speakingCls='speaking'; lastSpanEl=null; SPANS.length=0;
  fbLastEl=null;
}
// SourceBuffer takes one append at a time; everything else waits its turn.
function pumpAppend(){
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
  AU.el.play().then(()=>clearLocal(its('voice.play')),e=>{ AU.started=false; noPlay(e); });
}
function noPlay(e){
  log('warn','audio play blocked: '+e.message);
  localIssue(its('voice.play'),'error','The voice cannot play'+at+': '+e.message,
    'Click anywhere on this page once (the browser holds sound back until then), or check the output in Settings.');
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
  if(d>(clauseMode()?policy().safety:policy().drop_at)){   // hopeless backlog: jump toward live
    const to=Math.max(0,bufEnd()-policy().drop_to);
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
let fallbackMode=!('MediaSource' in window)||!MediaSource.isTypeSupported(mimeType);
function audioFallback(why){
  if(fallbackMode&&AU.broken) return;
  AU.broken=true; fallbackMode=true;
  log('warn','streaming playback unavailable ('+why+'); using per-sentence clips');
  jEvent('voice_fallback',{why:String(why).slice(0,120)});
  try{ if(AU.el) AU.el.pause(); }catch(e){}
}
// ---- fallback: reassemble each sentence and play it as its own clip ----------
// Firefox plays the voice this way. Whatever becomes of a clip, the next one is heard: a media key, or
// its output unplugged, in the middle of one was the end of the voice (until 2026-12-24).
let fbParts=[], fbQueue=[], fbNow=null, fbEnd=0;         // fbNow: the clip on the speaker
const FB_LATE_MS=5000;                          // this long past its end, it has stopped for good
// The row whose clip is on the speaker now, and the row the parts arriving are
// being gathered for. Discrete clips make this exact -- no timeline to map.
let fbCurEl=null, fbPartsEl=null, fbLastEl=null;
function fbDrift(){
  let s=fbNow?Math.max(0,fbEnd-performance.now())/1000:0;
  for(const c of fbQueue) s+=c.dur;
  return s;
}
function fbEnqueue(b64,last,el){
  if(el) fbPartsEl=el;
  if(b64) fbParts.push(b64Bytes(b64));
  if(!last||!fbParts.length) return;
  const clipEl=fbPartsEl, queue=fbQueue;
  const blob=new Blob(fbParts,{type:AU.mime}); fbParts=[];
  const url=URL.createObjectURL(blob);
  const probe=new Audio(url);
  probe.addEventListener('loadedmetadata',()=>{
    if(queue!==fbQueue) return URL.revokeObjectURL(url);         // hushed since
    const dur=isFinite(probe.duration)?probe.duration:2;
    fbQueue.push({url,dur,el:clipEl});
    if(fbDrift()>policy().drop_at){
      let dropped=0;
      while(fbQueue.length>1&&fbDrift()>policy().drop_to){ const c=fbQueue.shift(); dropped+=c.dur; URL.revokeObjectURL(c.url); }
      log('warn','TTS drift: dropped '+dropped.toFixed(1)+'s of queued audio');
    }
    fbPump();
  },{once:true});
  probe.addEventListener('error',()=>URL.revokeObjectURL(url),{once:true});
}
function fbPump(){
  if(fbNow||!fbQueue.length){ reflectDrift(); return; }
  const clip=fbQueue.shift(), a=fbNow=new Audio(clip.url);
  fbCurEl=clip.el||null; if(fbCurEl) fbLastEl=fbCurEl; markSpeaking();
  curRate=driftRate(clip.dur+fbQueue.reduce((s,c)=>s+c.dur,0));
  fbEnd=performance.now()+clip.dur/curRate*1000;
  a.preservesPitch=true; a.playbackRate=curRate;
  const play=()=>{
    if(a===fbNow) a.play().then(()=>clearLocal(its('voice.play')),e=>{ if(a===fbNow && e.name!=='AbortError'){ noPlay(e); fbOver(a); } });
  };
  a.addEventListener('ended',()=>fbOver(a)); a.addEventListener('error',()=>fbOver(a));
  a.addEventListener('pause',()=>{ if(a===fbNow && !a.ended){ log('info',PAUSED); setTimeout(play,200); } });
  applySink(a).finally(play);
  reflectDrift();
}
/** The clip on the speaker is over: said, broken, or stopped for good. */
function fbOver(a){
  if(a!==fbNow) return;                         // a broken one says so twice
  fbNow=fbCurEl=null; a.pause(); URL.revokeObjectURL(a.src);
  fbPump(); markSpeaking();
}
function reflectDrift(){ page.drift(audioDrift(),curRate); }
// Far behind the speaker: on the light (health.js) until it has caught up.
const BEHIND_SAY_S=25, BEHIND_DONE_S=10;
setInterval(()=>{
  if(!fallbackMode){ evictBehind(false); if(AU.el) applyDrift(); }
  else if(fbNow && performance.now()>fbEnd+FB_LATE_MS){ log('warn','voice: a sentence stopped in the middle: on to the next'); fbOver(fbNow); }
  reflectDrift(); markSpeaking(); sayOutput();
  const d=audioDrift();
  if(d>BEHIND_SAY_S) localIssue(its('voice.behind'),'warn','The voice is far behind the speaker'+at+' (over '+BEHIND_SAY_S+' s)',
    'It speeds up, and past 30 s leaves sentences out. A fast speaker does this; the Soniox voice keeps up better.');
  else if(d<BEHIND_DONE_S) clearLocal(its('voice.behind'));
},500);
function takeMime(){
  AU.mime=mimeType;
  if(!canStream()){
    if(!fallbackMode) log('warn','MediaSource can\'t play '+AU.mime+'; using per-sentence clips');
    fallbackMode=true;
  }
}
/** What the server paces this voice by, and only the loudspeaker knows (voice.player). */
function told(){
  const c=clauseMode() && !fallbackMode;
  return {out:name, queued_s:+(c?queuedAudioS():audioDrift()).toFixed(2), held_s:+(c?heldAudioS():0).toFixed(2)};
}
const me={name, page, told, AU, AUQ, applySink, playB64, capOpen, audioDrift, rerouteAudioOut, openAudioTicket, clauseMode, queuedAudioS, heldAudioS,
          schedulePace, audioSlice, closeAudioTicket, resetAudioTickets, hush, enqueueAudio, clearSpeaking, pumpAppend, takeMime,
          get fallbackMode(){ return fallbackMode; }, get clauseRate(){ return clauseRate; }, get paceAt(){ return paceAt; }};
players.push(me);
return me;
}

const canStream=()=>('MediaSource' in window) && MediaSource.isTypeSupported(mimeType);
export function takeAudioMime(mime){ if(mime) mimeType=mime; for(const p of players) p.takeMime(); }
/** The devices are others now: each voice goes where it belongs. */
export function rerouteAll(){ for(const p of players) p.rerouteAudioOut(); }

// The first one is always there: this computer's own choice of output, and all that Áron Lite needs.
export const first=makePlayer();
export const {page, AU, AUQ, applySink, playB64, capOpen, audioDrift, rerouteAudioOut, openAudioTicket, clauseMode, queuedAudioS, heldAudioS,
              schedulePace, audioSlice, closeAudioTicket, resetAudioTickets, hush, enqueueAudio, clearSpeaking, pumpAppend}=first;
