// The transcript: the server's rows, live words and captions as the channel brings them (aron/transcript.py),
// told to the rows that show them (rows.js): what was heard, and beside it the language whose tag is picked
// (lanes.js).
import {$, clearBtn, statusEl, transcript, ttsBox} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {RT, scheduleLatRender} from './latency.js';
import {setLight} from './lights.js';
import {caps, LANG_NAMES} from './caps.js';
import {activeSrc, takeDirection} from './languages.js';
import {renderLanes} from './lanes.js';
import {MODE_LABEL, serviceMode} from './mic.js';
import {engineSocket, listening, start, stop} from './listen.js';
import {J, adoptSession, keepRow, resumeService} from './record.js';
import {clearOutputs} from './outputs.js';
import {plan} from './settings.js';
import {clearLocal, localIssue} from './health.js';
import {replayURLs, speak, unmarkVoices, voices} from './player.js';
import {draw, empty, first, hasDraft, keepClips, live, markOf, setDraft, setEditable, setFirst, setFixed, setHeld, setLive, setRevised, show} from './rows.js';
import {myTurn, stopped} from '../shared/capture.js';
import {epochNow} from '../shared/clock.js';

// ---- the transcript from the server (aron/transcript.py) ------------------------------
// Every stream is the server's to decide: Soniox's own captions, the Router's and a
// translator's. Its audio socket carries only the audio up, and stays open
// through a mute: the server shuts Soniox's stream and keeps the last seconds for the reopen.
// Its rows, the words being heard and its captions come here on the channel, decided: this page shows
// them, plays their voice and keeps its copy of the record, whose rows the server writes itself.
// A translator's translation shows as it comes (transcript.draft), and its batch's voice is
// announced as its call goes (transcript.voice), so it is heard in the order the calls went.
export let engHere=null;            // the server's transcript, as last told
export let segCount=0;   // first-band captions received since Start
export function resetSegCount(){ segCount=0; }
export function engineOurs(){ return !!engHere && !!engHere.session && engHere.session===J.id; }
// The voice plays in one page: the one whose audio the server is using. Another page open on the
// same service shows the captions and stays quiet, or the room would hear the voice twice.
export function voiceHere(){ return listening && !!engHere && engHere.client===chan.client; }
/** The language a caption is in, among those its row has: its draft is over once it is there. */
function drafted(row){
  for(const lang of hasDraft(row.n)) if((row.lang===lang && row.tgt) || row.more?.[lang]?.tgt) setDraft(row.n,lang,null);
}
chan.on('transcript.row',d=>{
  if(!engineOurs()) return;
  keepRow(d.row);
  if(!d.here){ setFirst(Math.max(first,d.row.n+1)); return; }        // from before the last Clear
  if(live && live.seq===d.row.seq && d.row.src) setLive(null);
  drafted(d.row);
  draw(d.row.n);
});
chan.on('transcript.live',d=>{
  if(!engineOurs()) return;
  setLive(d.text.trim() || d.tail ? d : null);        // final words solid, the tentative tail dim, darkening as Soniox locks each word
  draw(J.rows.length);
});
// Why nothing is made of a row. No reason: its words are heard again, and something may be made of them.
chan.on('transcript.held',d=>{ if(engineOurs()){ setHeld(d.seq,d.note); draw(rowOf(d.seq)); } });
const rowOf=seq=>J.rows.findLast(j=>j && j.seq===seq)?.n||0;
chan.on('transcript.caption',c=>{
  if(!engineOurs()) return;
  if(c.kind!=='final'){                               // a seam, a quotation mark or an edit, set right
    setFixed(c.cap,c.text); draw(c.n);
    return;
  }
  setDraft(c.n,c.lang,null);
  if(!c.text){ const j=J.rows[c.n-1]; if(j) setHeld(j.seq,'(empty)'); }
  if(c.editable) setEditable(c.cap);
  draw(c.n);
  if(c.first ?? !c.band){                            // mic -> wall, and the count, are the first's on the room's screen
    if(voiceHere()) chan.sensor('caption.received',{cap:c.cap,at:epochNow()});
    segCount++;
  }
  // A spoken caption: its ticket is taken now, so captions are heard in the order they came. A translator's was
  // taken as its call went.
  if(!c.voiced && c.voice && voiceHere()) speak(c.voice,c.out,markOf(c.cap),list=>keepClips(c.cap,list));
});
chan.on('transcript.voice',d=>{ if(engineOurs() && voiceHere()) speak(d.voice,d.out,markOf(d.cap),list=>keepClips(d.cap,list)); });
// A translation as it comes, or why none did.
chan.on('transcript.draft',d=>{ if(engineOurs()){ setDraft(d.n,d.lang,d.text); draw(d.n); } });
chan.on('transcript.failed',d=>{ if(engineOurs()){ setDraft(d.n,d.lang,d.text,true); draw(d.n); } });
// What Soniox finalised where wet ink sent other words: the transcript's line. The translation stands.
chan.on('transcript.revised',d=>{ if(engineOurs()){ setRevised(d.seq,d.text); draw(rowOf(d.seq)); } });
chan.on('transcript.note',d=>{
  if(!engineOurs()) return;
  if(d.light) setLight('llm',d.light[0],d.light[1]);
});
chan.on('transcript.state',s=>engState(s));
export let engSnap=null;
chan.on('snapshot:transcript',d=>{
  engSnap=d;
  engState(d.state);
  if(engineOurs()) engView(d);
});
// The transcript as the server has it, in place of what this page showed: its rows since the
// last Clear (the newest copy this page has of each), the held ones and the row being heard.
export function engView(d){
  for(const row of d.rows){
    const local=J.rows[row.n-1];
    if(!local?.n || (row._rev||0)>(local._rev||0)) keepRow(row);
  }
  empty(d.from||1);
  for(const [seq,note] of Object.entries(d.held||{})) setHeld(+seq,note);
  for(const cap of Object.values(d.editable||{})) setEditable(cap);
  for(const more of Object.values(d.editable_more||{})) for(const cap of Object.values(more)) setEditable(cap);
  const l=d.live, j=l&&J.rows.findLast(x=>x && x.seq===l.seq);
  if(l && !(j && j.src)) setLive(l);
  draw();
}
function engState(s){
  const queued=!engHere || engHere.waiting!==s.waiting;
  const moved=engHere?.direction!==s.direction || engHere?.pending!==s.pending || engHere?.listening!==s.listening
      || String(engHere?.voices)!==String(s.voices) || String(engHere?.bands)!==String(s.bands);
  engHere=s;
  if(s.session && s.listening && s.audio) adoptSession(s);
  if(moved) takeDirection(s);
  // Another page is running this service: this one watches (and plays no voice).
  if(s.listening && s.audio && s.client!==chan.client && !listening){
    clearLocal('taken');
    localIssue('watching','warn','This page is watching: the service is running in another window',
      'Captions show here, but the voice plays and the microphone is heard in the other one. Close this page if it is not needed.');
  }else clearLocal('watching');
  if(queued) scheduleLatRender();                   // how many wait for the translator, on its chip
  engRejoin(s);
  if(!engineOurs()) return;
  if(s.from>first) empty(s.from);                   // cleared, here or in another window
  if(s.router) Object.assign(RT,s.router);
  if(engineSocket() && s.stream){
    const st=s.stream;
    if(st.state==='reconnecting') statusEl.textContent='No captions: '+st.text.replace(/^Captions have stopped: /,'');
    else if(statusEl.textContent.startsWith('No captions')) statusEl.textContent='';
    setLight('stt', st.state, st.text==='held'?'Pipeline held — '+MODE_LABEL[serviceMode].toLowerCase():st.text);
  }
  if(!s.listening && AUTO_STOP[s.stopped] && listening && engineSocket()){
    log('warn','auto-stopped '+AUTO_STOP[s.stopped]);
    stop();
    statusEl.textContent='Auto-stopped '+AUTO_STOP[s.stopped]+'.';
  }
}
// The server is still listening to a session whose page went away (reloaded, crashed): this page
// takes it up, as a page reopened after a crash does, and listens on. Not one that was stopped here
// while the link to the server was down.
let engRejoining=false;
export async function engRejoin(s){
  if(engRejoining || listening || !s || !s.listening || s.audio || !s.session || !caps.stt_stream) return;
  engRejoining=true;
  try{
    await myTurn();
    if(!J.started) await resumeService();
    if(J.id===engHere?.session && J.id!==stopped && !listening && engHere.listening && !engHere.audio){
      log('info','the server was still listening: carrying on');
      const note=document.querySelector('.resume-note'); if(note) note.remove();
      await start();
    }
  }finally{ engRejoining=false; }
}
// What the server's voice paces itself by, and what this page has, twice a second.
setInterval(()=>{
  if(!listening || !engineSocket()) return;
  if(ttsBox.checked && caps.tts) for(const p of voices()) chan.sensor('voice.player',p.told());
},500);
function clearCaptions(){
  empty(J.rows.length+1);                            // the sentence in progress goes on in a new row
  clearOutputs();                                    // the projector, the website and the ProPresenter message
  for(const u of replayURLs) URL.revokeObjectURL(u);   // release cached replay clips
  replayURLs.clear();
  unmarkVoices();                                    // the marked rows just went with them
  log('info','captions cleared');
}
clearBtn.addEventListener('click',clearCaptions);

// Auto-standby: stop listening after three hours with nothing captioned, so a
// session left running by accident can't keep spending credits for days.
// Three hours (since 2026-10-18): ten minutes stopped a service mid-way -- a
// choir set held the pipeline for over ten minutes and nobody was left
// listening when the next speaker began. A music hold costs nothing anyway.
// Captions, not words, since 2026-12-07: stray words kept an empty church
// listening all night. Twenty minutes with the input dead flat (2026-11-30):
// nothing is coming in.
const AUTO_STOP={idle:'after 3 h with nothing captioned', flat:'after 20 min with no sound'};   // the server's (aron/transcript.py): it says so here

// ---- the language shown --------------------------------------------------------------
export function layLanes(){ renderLanes(); }           // the languages are others: a tag may be gone, and what is shown with it
const CODE=/^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/;
export function showLane(code){
  if(!CODE.test(code||'')) return;
  transcript.classList.toggle('said',!!plan.out?.text?.includes(code));       // a row spoken in it: the phones show it as it was said
  show(code);
  laneHeads();
}
// The header over the original: the language being spoken (the source). Over the language
// shown, its name and what its tag says, are lanes.js's.
function laneHeads(){
  const src=$('srcHead'); if(!src) return;
  src.textContent=activeSrc ? 'Original · '+(LANG_NAMES[activeSrc]||activeSrc) : 'Original';
}
