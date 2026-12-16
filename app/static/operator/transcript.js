// The transcript: the server's rows, live words and captions as the channel brings them
// (aron/transcript.py), in the two-column grid: what was heard, and the language whose tag is
// picked (lanes.js), every row keeping a cell for each language; an edit by hand; Replay.
import {$, clearBtn, mtDot, statusEl, transcript, ttsBox} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {inkLanded, inkSeg, noteLat, noteReason, resetLat, RT, scheduleLatRender} from './latency.js';
import {setCacheLight, setDot, setStreamLight} from './lights.js';
import {caps, LANG_NAMES} from './caps.js';
import {activeSrc, autoFlip, homeLang, langs, sessionPair, setAutoFlip, several, takeDirection, takeHome,
        voiceCan} from './languages.js';
import {renderLanes} from './lanes.js';
import {MODE_LABEL, serviceMode} from './mic.js';
import {engineSocket, engineTell, listening, start, stop} from './listen.js';
import {J, jEvent, jr, resumeService} from './record.js';
import {castBands, clearOutputs, wallBandsFollow, wallBandsN} from './outputs.js';
import {clearLocal, localIssue} from './health.js';
import {ttsParams} from './voice.js';
import {applySink, AU, audioDrift, capOpen, clauseMode, clearSpeaking, fallbackMode, heldAudioS,
        openAudioTicket, queuedAudioS} from './player.js';

// ---- the transcript from the server (aron/transcript.py) ------------------------------
// Every stream is the server's to decide: Soniox's own captions, the Router's and a
// translator's. Its audio socket carries only the audio up, and stays open
// through a mute: the server shuts Soniox's stream and keeps the last seconds for the reopen.
// Its rows, the live row and its captions come here on the channel, decided: this page shows
// them, plays their voice and keeps its copy of the record, whose rows the server writes itself.
// A translator's translation shows as it comes (transcript.draft), and its batch's voice is
// announced as its call goes (transcript.voice), so it is heard in the order the calls went.
export let engHere=null;            // the server's transcript, as last told
export let seqCounter=0, segCount=0;   // the last row's seq this page knows; the captions since Start
export function resetSegCount(){ segCount=0; }
// This page's count of captions, which the server's go on from (the hello's caps): it starts
// at the time the page loaded, not at 0, so no id is used twice across reloads -- a projector
// ignores one it has retired for good.
export let castSeq=Date.now();
export function engineOurs(){ return !!engHere && !!engHere.session && engHere.session===J.id; }
function engKey(j){ return j.seq!=null ? j.seq : 'n'+j.n; }
function engRec(j){
  let rec=srcRows.get(engKey(j));
  if(rec) return rec;
  const el=document.createElement('div'), cells=laneCells(j);
  el.className=j.seq!=null?'line src pending':'line src empty'; if(j.seq!=null) el.textContent='…';
  placeRow(el,cells);
  rec=rowRec(el,cells,j);
  srcRows.set(engKey(j),rec);
  return rec;
}
// A row as the panel keeps it: what was heard, its cells, the language it was spoken in. Its
// tgtEl is the cell of its own caption (the one the voice says).
function rowRec(el,cells,j){
  return {el,cells,lang:null,j, get tgtEl(){ return cellOf(this.cells,ownLang(this.j)); }};
}
// A new row, at the top (the newest is): what was heard, then its cells. quiet: a row of the
// record put back, which neither grows in nor pushes the oldest out.
export function placeRow(el,cells,quiet){
  const top=transcript.firstChild;
  transcript.insertBefore(el,top);
  for(const c of cells) transcript.insertBefore(c,top);
  if(quiet) return;
  keepRows();
  nudgeInRow([el,...cells]);
}
// The panel shows the newest KEEP_ROWS rows; the record keeps them all. Every row is laid out in
// one grid, so a new one costs as much as all the rows there: a three-hour service stalled the
// page 200-300 ms a row past about 2,400 of them (drill D7, #227).
export const KEEP_ROWS=1000;
export function keepRows(){
  while(transcript.childNodes.length>(1+LANES.length)*KEEP_ROWS){
    for(let x=transcript.lastChild;x;x=transcript.lastChild){   // the oldest row: its cells, then what was heard
      const rec=x.j&&srcRows.get(engKey(x.j));
      if(rec && rec.cells.includes(x)) srcRows.delete(engKey(x.j));
      x.remove();
      if(x.classList && x.classList.contains('src')) break;
    }
  }
}
// The record's copy of a row the server wrote: not sent back, unless the server has lost it.
function engKeep(j){
  if(!j || !j.n) return;
  while(J.rows.length<j.n-1) J.rows.push({});
  J.rows[j.n-1]=j;
  if(jr.id===J.id) jr.rows[j.n-1]=JSON.stringify(j);
  if(j.seq>seqCounter) seqCounter=j.seq;
}
// One ear's line under a Soniox row: its text first, so it starts where Soniox's
// does and reads word for word against it, then a tiny tag naming the ear.
function earLine(label,text,cls){
  const line=document.createElement('span'); line.className='ear'+(cls?' '+cls:'');
  const t=document.createElement('span'); t.className='et'; t.textContent=text;
  const g=document.createElement('span'); g.className='etag'; g.textContent=label;
  line.append(t,g); return line;
}
// A sealed row's source: what was heard, its language, and each ear's reading (tagged sent
// when the translator was given it).
function engSource(rec,j){
  if(!j.src) return;
  rec.lang=j.src_lang||rec.lang;
  restCell(rec);
  rec.el.className='line src heard'; rec.el.textContent=j.src;
  const lb=langBadge(rec.lang); if(lb) rec.el.appendChild(lb);
  const ears=j.ears||{}, sent=j.ears_sent||{};
  for(const label of new Set([...Object.keys(ears),...Object.keys(sent)])){
    const line=earLine(label, label in sent?sent[label]:ears[label], 'kept'); line.dataset.ear=label;
    if(label in sent){ line.classList.add('sent'); line.querySelector('.etag').textContent=label+' · sent';
      line.title=label+' — the translator was given exactly this beside Soniox’s text.'; }
    else line.title=label+' — what this recognizer heard for this row. Tagged sent: the translator was given exactly this.';
    rec.el.appendChild(line);
  }
}
function engCaption(cell,text,by,lang){
  setTgtLine(cell,text,'',null,1);
  laneTag(cell,lang);
  if(by){ cell.classList.add('hasby'); cell.appendChild(badge('by',by)); }   // who translated it (Router): faint, bottom right
}
// A spoken caption: its ticket is taken now, so captions are heard in the order they came.
// The voice plays in one page: the one whose audio the server is using. Another page open on the
// same service shows the captions and stays quiet, or the room would hear the voice twice.
export function voiceHere(){ return listening && !!engHere && engHere.client===chan.client; }
function engVoice(c,cell){
  if(!c.voice || !voiceHere()){ if(cell && caps.tts && voiceCan(c.lang)) addReplay(cell,c.text,[],c.lang); return; }
  capOpen(c.voice,openAudioTicket(cell,cell&&cell.j&&cell.j.spoke),clips=>{ if(cell) addReplay(cell,c.text,clips,c.lang); });
}
chan.on('transcript.row',d=>{
  if(!engineOurs()) return;
  engKeep(d.row);
  if(d.here){ const rec=engRec(d.row); rec.j=d.row; for(const c of rec.cells) c.j=d.row; engSource(rec,d.row); }
});
chan.on('transcript.live',d=>{
  if(!engineOurs()) return;
  const rec=srcRows.get(d.seq); if(!rec) return;
  rec.el.className='line src heard'; rec.el.textContent='';
  // final words solid, the tentative tail dim (.prov), darkening as Soniox locks each word
  if(d.text.trim()) rec.el.appendChild(document.createTextNode(d.text));
  if(d.tail){ const sp=document.createElement('span'); sp.className='prov'; sp.textContent=d.tail; rec.el.appendChild(sp); }
});
chan.on('transcript.held',d=>{
  if(!engineOurs()) return;
  const rec=srcRows.get(d.seq); if(rec) engHeld(rec,d.note);
});
// A row nothing is made of: why, in each language's cell (one of them shows), unless it has a
// caption: one may be up as its language is taken away. No reason: its words are heard again, and
// something may be made of them.
function engHeld(rec,note){
  for(const c of rec.cells) if(!capOf(rec.j,c.dataset.lang)){ c.className='line tgt '+(note?'skip':'pending'); c.textContent=note; }
}
chan.on('transcript.caption',c=>{
  if(!engineOurs()) return;
  const k=parseInt(String(c.cap).slice(1),10); if(k>castSeq) castSeq=k;
  const cell=engCell(c.n,c.lang), reads=c.cell||c.text;   // a language's own stream can put two captions in a row: what the cell reads
  if(c.kind!=='final'){
    const node=cell&&[...cell.childNodes].find(x=>x.nodeType===3);
    if(node) node.nodeValue=reads;                   // a seam, a quotation mark or an edit, set right
    return;
  }
  if(cell){ engCaption(cell,reads||'(empty)',c.by,c.lang); if(c.editable) engEditable(cell,c.cap,c.lang); }
  if(!c.band){                                       // mic -> wall, and the count, are the first band's
    inkSeg(c.cap,c.said); inkLanded(c.cap,c.text);
    segCount++;
  }
  if(!c.voiced) engVoice(c,cell);                    // a translator's: its ticket was taken as its call went
});
// A translator's caption: a click corrects it, on the server (transcript.edit).
function engEditable(cell,cap,lang){ cell._segId=cap; cell._tgtLang=lang; cell.classList.add('editable'); }
// A row's cell for a language (none named: the row's own caption's), while the panel shows it.
function engCell(n,lang){
  const j=J.rows[n-1], rec=j&&srcRows.get(engKey(j)), cell=rec&&cellOf(rec.cells,lang||ownLang(j));
  return cell&&cell.isConnected?cell:null;
}
chan.on('transcript.voice',d=>{
  if(!engineOurs() || !voiceHere()) return;
  const cell=engCell(d.n,d.lang);
  capOpen(d.voice,openAudioTicket(cell,d.t||0),clips=>{ if(cell && cell.classList.contains('editable')) addReplay(cell,cellText(cell),clips,d.lang); });
});
// A translation as it comes, or why none did: after what the cell has, if the row has a caption there.
function engAfter(cell,d,cls){ setTgtLine(cell,[capOf(J.rows[d.n-1],cell.dataset.lang),d.text].filter(Boolean).join(' '),cls,null,1); }
chan.on('transcript.draft',d=>{ if(engineOurs()){ const cell=engCell(d.n,d.lang); if(cell){ engAfter(cell,d,''); laneTag(cell,d.lang); } } });
chan.on('transcript.failed',d=>{ if(engineOurs()){ const cell=engCell(d.n,d.lang); if(cell) engAfter(cell,d,'err'); } });
// What Soniox finalised where wet ink sent other words: the transcript's line. The translation stands.
chan.on('transcript.revised',d=>{
  if(!engineOurs()) return;
  const rec=srcRows.get(d.seq), node=rec&&[...rec.el.childNodes].find(x=>x.nodeType===3);
  if(node) node.nodeValue=d.text;
});
chan.on('transcript.note',d=>{
  if(!engineOurs()) return;
  if(d.lat) noteLat(d.lat[0],d.lat[1]);
  else if(d.reason) noteReason(d.reason);
  else if(d.light) setDot(mtDot,d.light[0],d.light[1]);
  else if(d.cache) setCacheLight(d.cache[0],d.cache[1]);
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
  for(const row of d.rows) if(!J.rows[row.n-1] || !J.rows[row.n-1].n) engKeep(row);
  transcript.textContent=''; srcRows.clear();
  for(let n=Math.max(d.from,J.rows.length-KEEP_ROWS+1);n<=J.rows.length;n++){
    const j=J.rows[n-1]; if(!j || !j.n) continue;
    const rec=engRec(j); engSource(rec,j);
    fillCells(rec.cells,j);
  }
  for(const [seq,note] of Object.entries(d.held||{})){ const rec=srcRows.get(+seq); if(rec) engHeld(rec,note); }
  for(const [n,cap] of Object.entries(d.editable||{})){ const cell=engCell(+n,J.rows[n-1].lang); if(cell) engEditable(cell,cap,J.rows[n-1].lang); }
  for(const [n,more] of Object.entries(d.editable_more||{}))
    for(const [lang,cap] of Object.entries(more)){ const cell=engCell(+n,lang); if(cell) engEditable(cell,cap,lang); }
  const live=d.live, rec=live&&srcRows.get(live.seq);
  if(rec && !rec.j.src){ rec.el.className='line src heard'; rec.el.textContent=live.text+(live.tail||''); }
}
function engState(s){
  const queued=!engHere || engHere.waiting!==s.waiting, wasOff=!!engHere && engHere.auto_flip===false;
  engHere=s;
  // Another page is running this service: this one watches (and plays no voice).
  if(s.listening && s.audio && s.client!==chan.client && !listening)
    localIssue('watching','warn','This page is watching: the service is running in another window',
      'Captions show here, but the voice plays and the microphone is heard in the other one. Close this page if it is not needed.');
  else clearLocal('watching');
  if(queued) scheduleLatRender();                   // the header's translator queue
  if(wallBandsN()!==castBands) wallBandsFollow();   // the wall goes with the captions
  engRejoin(s);
  if(!engineOurs()) return;
  if(s.caps>castSeq) castSeq=s.caps;                // a caption this page missed: its own count goes past it
  // Of the languages ticked now: the server may not have heard of a change yet. And Auto goes off
  // here as it goes off there, not at each word from before it heard that Auto is on again.
  if(s.direction && langs.length>=2 && langs.includes(s.direction) && s.direction!==activeSrc) takeDirection(s.direction);
  if(s.auto_flip===false && !wasOff && autoFlip) setAutoFlip(false);
  if(s.home && s.home!==homeLang) takeHome(s.home);
  if(s.router) Object.assign(RT,s.router);
  if(engineSocket() && s.stream){
    const st=s.stream;
    if(st.state==='reconnecting') statusEl.textContent='No captions: '+st.text.replace(/^Captions have stopped: /,'');
    else if(statusEl.textContent.startsWith('No captions')) statusEl.textContent='';
    setStreamLight(st.state, st.text==='held'?'Pipeline held — '+MODE_LABEL[serviceMode].toLowerCase():st.text||'Idle');
  }
  if(!s.listening && AUTO_STOP[s.stopped] && listening && engineSocket()){
    log('warn','auto-stopped '+AUTO_STOP[s.stopped]);
    stop();
    statusEl.textContent='Auto-stopped '+AUTO_STOP[s.stopped]+'.';
  }
}
// The server is still listening to a session whose page went away (reloaded, crashed): this page
// takes it up, as a page reopened after a crash does, and listens on.
let engRejoining=false;
export async function engRejoin(s){
  if(engRejoining || listening || !s || !s.listening || s.audio || !s.session || !caps.stt_stream) return;
  engRejoining=true;
  try{
    if(!J.started) await resumeService();
    if(J.id===s.session && !listening && engHere && engHere.listening && !engHere.audio){
      log('info','the server was still listening: carrying on');
      const note=document.querySelector('.resume-note'); if(note) note.remove();
      await start();
    }
  }finally{ engRejoining=false; }
}
// What the server's voice paces itself by, and what this page has, twice a second.
setInterval(()=>{
  if(!listening || !engineSocket()) return;
  engineTell();
  if(ttsBox.checked && caps.tts){
    const c=clauseMode()&&!fallbackMode;
    chan.sensor('voice.player',{queued_s:+(c?queuedAudioS():audioDrift()).toFixed(2), held_s:+(c?heldAudioS():0).toFixed(2)});
  }
},500);
function clearCaptions(){
  jEvent('clear',{rows:J.rows.length});                // the record keeps every row
  transcript.textContent=''; srcRows.clear();        // the sentence in progress goes on in a new row
  clearOutputs();                                    // the projector, the website and the ProPresenter message
  for(const u of replayURLs) URL.revokeObjectURL(u);   // release cached replay clips
  replayURLs.clear();
  resetLat();                                        // …and the stage/Debug latency averages
  clearSpeaking();                                   // the marked row just went with them
  log('info','captions cleared');
}
clearBtn.addEventListener('click',clearCaptions);

// ---- HTML transcript export ------------------------------------------------
// Just the caption text of a grid cell: setSrcLine/setTgtLine set textContent
// then append badge/lang/replay ELEMENTS, so the caption is exactly the cell's
// text nodes (the element children are excluded).
function cellText(cell){
  let s=''; for(const n of cell.childNodes) if(n.nodeType===3) s+=n.nodeValue;
  return s.trim();
}

// Auto-standby: stop listening after three hours with nothing captioned, so a
// session left running by accident can't keep spending credits for days.
// Three hours (Joseph, 2026-10-18): ten minutes stopped a service mid-way -- a
// choir set held the pipeline for over ten minutes and nobody was left
// listening when the next speaker began. A music hold costs nothing anyway.
// Captions, not words, since 2026-12-07: stray words kept an empty church
// listening all night. Twenty minutes with the input dead flat (2026-11-30):
// nothing is coming in.
const AUTO_STOP={idle:'after 3 h with nothing captioned', flat:'after 20 min with no sound'};   // the server's (aron/transcript.py): it says so here

// ---- transcript (one scrolling 2-column grid, source|translation) ----------
// Invariant: the left cell of every row always holds source (heard) text,
// whatever language it was spoken in; the right cell holds the fixed target
// language's output. Cells are appended in (source, translation) PAIRS so the
// grid keeps them on the same row -- a translation lands in the tgt cell of the
// source row it came from (see pumpTranslate), so the two line up instead of
// drifting. Column assignment never depends on the detected source language --
// the source can be anything and is purely a per-row display badge.
// No auto-scroll: rows are prepended so the newest sits at the TOP, already in
// view when you're following (no scrolling needed). When you scroll down to
// re-read, the browser's scroll anchoring (overflow-anchor:auto on #transcript)
// keeps your position stable as new rows are inserted above -- verified: at the
// top the newest stays visible; scrolled down, scrollTop is adjusted by the new
// row's height so your line doesn't jump.
export const srcRows=new Map();
export function langBadge(lang){
  if(!lang) return null;
  const s=document.createElement('span'); s.className='langtag';
  s.textContent=LANG_NAMES[lang]||lang;
  return s;
}

// ---- a cell for each language ------------------------------------------------------
// Every row has a cell for each of the service's languages, in their order, and the panel shows
// one: the language whose tag is picked (lanes.js), by a rule of its own (showLane), so a click
// on another tag is instant and every cell goes on filling while it is hidden. A caption goes to
// its language's cell: the row's own caption (j.tgt, j.lang) or one of its more (j.more), each in
// its language. A row spoken in one of them has nothing for it: that cell rests. The cells follow
// the languages (setLangs calls layLanes): a language added gets a cell in every row, filled from
// the record; one taken away takes its cells.
let LANES=[];
const nameOf=c=>LANG_NAMES[c]||c;
const isSrc=x=>!!(x.classList && x.classList.contains('src'));
const CODE=/^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$/;
// A row's cells, one for each language (record.js puts saved rows back with these too).
export function laneCells(j){
  return LANES.map(code=>{
    const c=document.createElement('div'); c.className='line tgt pending'; c.j=j; c.setAttribute('data-lang',code);
    return c;
  });
}
function cellOf(cells,lang){ return cells.find(c=>c.dataset.lang===lang) || null; }
// The language of a row's own caption, before the caption says (a translator's draft names none
// with one or two languages): one language, that one; two, the other than the one it was spoken in.
function ownLang(j){
  if(j && j.lang) return j.lang;
  const p=sessionPair();
  if(p){ const src=j && p.includes(j.src_lang) ? j.src_lang : activeSrc; return src===p[0] ? p[1] : p[0]; }
  return several() ? langs.slice(1).map(c=>c===activeSrc?langs[0]:c)[0] : langs[0];
}
// What a row has in a language, in the record: its own caption, or one of its more.
function capOf(j,lang){ return !j?'' : j.tgt && (j.lang||ownLang(j))===lang ? j.tgt : ((j.more||{})[lang]||{}).tgt||''; }
// The record's captions into a row's cells: its own, and its more.
export function fillCells(cells,j){
  if(!j) return;
  if(j.tgt){ const c=cellOf(cells,j.lang||ownLang(j)); if(c) engCaption(c,j.tgt,j.route?j.by:'',j.lang); }
  for(const [lang,m] of Object.entries(j.more||{})){
    const c=cellOf(cells,lang); if(c && m && m.tgt) engCaption(c,m.tgt,m.route?m.by:'',lang);
  }
}
// The cell of the language the row was spoken in: nothing will come for it.
function restCell(rec){
  if(LANES.length<2 || !rec.lang) return;
  const c=cellOf(rec.cells,rec.lang);
  if(c && c.classList.contains('pending') && !c.childNodes.length) c.className='line tgt rest';
}
// A caption in another language than its cell's (it should not happen): it says which.
function laneTag(cell,lang){
  if(!lang || !cell.dataset.lang || lang===cell.dataset.lang) return;
  const t=langBadge(lang); if(t) cell.appendChild(t);
}
export function layLanes(){
  const want=langs.filter(c=>CODE.test(c));
  if(want.join()!==LANES.join()){
    LANES=want;
    const kids=[...transcript.childNodes];
    for(let i=0;i<kids.length;){                       // row by row: what was heard, then its cells
      let e=i+1; while(e<kids.length && !isSrc(kids[e])) e++;
      const had=kids.slice(i+1,e), at=kids[e]||null, j=had.length?had[0].j:null;
      const cells=LANES.map(code=>{
        let c=cellOf(had,code);
        if(!c){
          c=document.createElement('div'); c.className='line tgt pending'; c.j=j; c.setAttribute('data-lang',code);
          fillCells([c],j);
        }
        return c;
      });
      for(const c of had) if(!cells.includes(c)) c.remove();
      for(const c of cells) transcript.insertBefore(c,at);   // in the languages' order
      const rec=j&&srcRows.get(engKey(j));
      if(rec && rec.el===kids[i]){ rec.cells=cells; restCell(rec); }
      i=e;
    }
  }
  renderLanes();
}
// The language shown beside the original: one rule hides every other language's cells.
const laneRule=document.createElement('style');
(document.querySelector('head')||document.body).appendChild(laneRule);
export let shownLang='';
export function showLane(code){
  if(!CODE.test(code||'')) return;
  if(code!==shownLang){
    shownLang=code;
    laneRule.textContent='#transcript > .line.tgt:not([data-lang="'+code+'"]) { display:none; }';
  }
  laneHeads();
}
// The header over the original: the language being spoken (the source). Over the language
// shown, its name and what its tag says, are lanes.js's.
function laneHeads(){
  const src=$('srcHead'); if(!src) return;
  src.textContent=langs.length>=2 && activeSrc ? 'Original · '+nameOf(activeSrc) : 'Original';
}
const reducedMotion = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : {matches:false};
// Rows are prepended, so a new one displaces everything below it by its own height
// in a single frame. Grow it in from nothing instead: the rows below are pushed
// down over ~220ms by ordinary layout, which reads as a gentle nudge rather than a
// jump. fill:none, so a frameless (backgrounded) window just gets the end state.
// Deliberately margin, not height: the two-line floor above is a min-height, and
// min-height wins over an animated height -- the row would sit pinned at the floor
// for the first half of the animation and then jump, which is the opposite of the
// point. A negative top margin collapses the row's contribution to the grid the
// same way, with nothing to override it. Skipped while the window is hidden (no
// frames to animate with, and an animation held at its first keyframe would leave
// the row collapsed); visibilitychange cancels any that were already in flight.
function nudgeInRow(els){
  if(reducedMotion.matches || document.hidden) return;
  const h=Math.max(...els.map(el=>el.offsetHeight));
  if(!h) return;
  for(const el of els)
    el.animate([{marginTop:(-h)+'px', opacity:0},{marginTop:'0px', opacity:1}],
               {duration:220, easing:'cubic-bezier(.22,.61,.36,1)'});
}
document.addEventListener('visibilitychange',()=>{
  if(document.hidden)
    for(const el of transcript.children) el.getAnimations().forEach(x=>x.cancel());
});
function setTgtLine(el,text,cls,lat,batchN){
  el.className='line tgt'+(cls?' '+cls:''); el.textContent=text;
  if(batchN&&batchN>1) el.appendChild(badge('bn','⋯'+batchN));  // coalesced N phrases
  if(lat) el.appendChild(badge('lat',lat+'s'));
}
function badge(cls,txt){ const s=document.createElement('span'); s.className=cls; s.textContent=txt; return s; }
export function playB64(b64,mime){ try{ const a=new Audio('data:'+(mime||AU.mime)+';base64,'+b64); applySink(a).finally(()=>a.play().catch(()=>{})); }catch{} }
// Cached replay clips: the per-sentence audio already streamed for a line is kept
// as Blob URLs (registry so Clear can revoke them all) and replayed sequentially
// -- each clip is a complete, independently decodable file, so chained playback
// via onended is the safe alternative to splicing encoded audio by hand.
export const replayURLs=new Set();
export function partsToClipURL(parts){
  try{ return URL.createObjectURL(new Blob(parts,{type:AU.mime})); }
  catch(e){ return null; }
}
function playSeq(urls){
  const u=urls.shift(); if(!u) return;
  const a=new Audio(u); a.onended=a.onerror=()=>playSeq(urls);
  applySink(a).finally(()=>a.play().catch(()=>{}));
}
// Replay button on a translated line. Plays the clips that already streamed for
// this line (no network, no ElevenLabs credits); falls back to on-demand /speak
// synthesis when there are none (Speak was off, or that line's TTS failed).
// Never goes through the live drift queue.
function addReplay(el,text,clips,lang){
  // Remember what this line was translated INTO. Soniox needs the language
  // named explicitly, and by replay time the target picker may have moved on,
  // so the line carries its own rather than borrowing the current selection.
  if(lang) el._tgtLang=lang;
  const b=document.createElement('button'); b.className='replay'; b.textContent='▶';
  b.title='Replay speech';
  b.setAttribute('aria-label','Replay spoken translation');
  // What the voice actually said, when that is not what this line reads: the
  // clips were cut from the stream as it arrived, while the caption is the
  // settled final (dropCommittedPrefix can strip a repeated opening sentence
  // after it was already spoken), so a Replay that surprises the operator can
  // at least explain itself in its own tooltip.
  const spoken=(clips||[]).map(c=>c.text).filter(Boolean).join(' ').trim();
  if(spoken && spoken!==text.trim()) b.title='Replay speech (spoken: '+spoken+')';
  let cached=null;
  b.onclick=async()=>{
    if(clips&&clips.length){ playSeq(clips.map(c=>c.u)); return; }
    if(cached){ playB64(cached.b64,cached.mime); return; }
    b.disabled=true;
    try{
      const r=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text,target_lang:el._tgtLang||'',...ttsParams()})});
      const d=await r.json();
      if(d.audio){ cached={b64:d.audio,mime:d.mime}; playB64(cached.b64,cached.mime); }
      else log('warn','replay: '+(d.error||'no audio'));
    }catch(e){ log('warn','replay failed: '+e.message); }
    finally{ b.disabled=false; }
  };
  el.appendChild(b);
}

// ---- click-to-edit a finalized translation ---------------------------------
// Cloud MT gets a name, a number or a turn of phrase wrong now and then. Rather
// than let the mistake stand on the wall, the operator clicks the translated
// line, fixes the text, and presses Enter: the server puts it everywhere the
// caption shows and in the record (transcript.edit), and Replay re-synthesizes
// the corrected words. Only a translator's captions are editable (engEditable).
// The source (heard) column never is -- it is the record of what was said.
function beginEdit(cell){
  if(cell.dataset.editing) return;
  const cur=cellText(cell);
  const savedKids=[...cell.childNodes];           // text node(s) + badges + replay
  cell.dataset.editing='1';
  const ta=document.createElement('textarea');
  ta.className='edit'; ta.value=cur; ta.setAttribute('aria-label','Edit translation');
  cell.textContent='';                            // hide text + badges while editing
  cell.appendChild(ta);
  const autosize=()=>{ ta.style.height='auto'; ta.style.height=ta.scrollHeight+'px'; };
  autosize(); ta.addEventListener('input',autosize);
  ta.focus();
  const len=ta.value.length; ta.setSelectionRange(len,len);   // cursor at end
  let closed=false;
  const finish=(save)=>{
    if(closed) return; closed=true;
    delete cell.dataset.editing;
    const val=ta.value.trim();
    cell.textContent='';
    if(save && val && val!==cur){
      cell.appendChild(document.createTextNode(val));
      // Re-attach the original badges (latency, ⋯N, source-lang) but NOT the old
      // Replay -- a fresh one is bound below so it speaks the corrected text.
      for(const n of savedKids)
        if(n.nodeType!==3 && !n.classList.contains('replay')) cell.appendChild(n);
      cell.classList.add('edited');
      chan.cmd('transcript.edit',{cap:cell._segId,text:val}).catch(e=>log('warn','edit: '+e.message));
      if(caps.tts && voiceCan(cell._tgtLang)) addReplay(cell, val, [], cell._tgtLang);  // empty clips -> /speak re-synth
    }else{
      for(const n of savedKids) cell.appendChild(n);     // restore verbatim
    }
  };
  ta.addEventListener('keydown',ev=>{
    if(ev.key==='Enter' && !ev.shiftKey){ ev.preventDefault(); finish(true); }
    else if(ev.key==='Escape'){ ev.preventDefault(); finish(false); }
  });
  ta.addEventListener('blur',()=>finish(true));   // click away = commit
}
// One delegated listener: a click on any settled target cell (but not its Replay
// button) opens the editor. Delegation means rows added later are covered too.
transcript.addEventListener('click',e=>{
  const cell=e.target.closest && e.target.closest('.line.tgt.editable');
  if(!cell || cell.dataset.editing) return;
  if(e.target.closest('.replay')) return;         // Replay handles its own click
  beginEdit(cell);
});
