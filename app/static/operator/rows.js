// The rows of the transcript: the Original, and beside it what the language shown has of it. A row is a packet of
// the voice, and its left side has exactly the words that its right side translates: what stands where is worked
// out from the record (shared/pairs.js). This draws the rows, the newest at the top, and again where something has
// changed; it marks the one the loudspeaker is on, plays one again, and takes a correction by hand.
import {transcript} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {activeSrc, langs, voiceCan} from './languages.js';
import {playerFor} from './player.js';
import {J} from './record.js';
import {pairs} from '../shared/pairs.js';

/** The panel shows the newest KEEP_ROWS rows of the record, which keeps them all. Every row is laid out in one
 *  grid, so a new one costs as much as all the rows there: a three-hour service stalled the page 200-300 ms a row
 *  past about 2,400 of them (drill D7, #227). */
export const KEEP_ROWS=1000;
const SETTLED=12;                                // a caption comes no later than so many rows of the record after its words

// What this window knows beside the record. held: why nothing is made of a row, by its seq. fixed: a caption as it was
// set right on the wall, by its id. clips: its voice, kept for Replay.
export let first=1, live=null, shownLang='';     // the first row since the last Clear; the words being heard; the language shown
const held=new Map(), revised=new Map(), fixed=new Map(), clips=new Map(), editable=new Set();
let drafts=[];
export const drawn=[];                           // the oldest first: {row, src, tgt}: what stands there (pairs.js), and its two cells

/** The language of a row's own caption, where it does not say: with one language, that one; with two, the other than
 *  the one it was spoken in. */
const ownLang=j=>j.lang || langs.find(c=>c!==(j.src_lang||activeSrc)) || langs[0];

/** Row n of the record has changed, or (0) anything may have: what stands from there on is read again. */
export function draw(n=0){
  const end=J.rows.length, floor=Math.max(first,end-KEEP_ROWS+1);
  while(drawn.length && drawn[0].row.hi<floor) gone(drawn.shift());
  // From the last row that begins with one of the record's, that far back that nothing before it can change.
  let k=drawn.length, from=0;
  for(let lo=Infinity;n && k>0 && !from;){
    const {begins}=drawn[--k].row;
    lo=Math.min(lo,drawn[k].row.lo);
    if(begins && begins<=Math.min(n,end-SETTLED) && lo>=begins && (!k || drawn[k-1].row.hi<begins)) from=begins;
  }
  if(!from) k=0;
  const rows=pairs(J.rows.slice((from||floor)-1,end),shownLang,{own:ownLang, live, said:j=>revised.get(j.seq),
    text:cap=>fixed.get(cap), note:j=>held.get(j.seq)||'', drafts:drafts.filter(d=>d.lang===shownLang)});
  const was=drawn.splice(k);
  rows.forEach((row,i)=>{
    const d=was[i]||made(n>0 && i===rows.length-1);
    d.row=row; fill(d); drawn.push(d);
  });
  for(const d of was.slice(rows.length)) gone(d);
  mark();
}
function made(grows){
  const d={src:document.createElement('div'),tgt:document.createElement('div'),left:'',right:''}, top=transcript.firstChild;
  transcript.insertBefore(d.src,top); transcript.insertBefore(d.tgt,top);
  d.tgt.addEventListener('click',e=>{ const s=e.target.closest('.cap.editable'); if(s && !d.editing) edit(d,d.row.tgt[+s.dataset.i],s); });
  if(grows) queueMicrotask(()=>nudgeIn([d.src,d.tgt]));
  return d;
}
function gone(d){ d.src.remove(); d.tgt.remove(); }

// ---- one row ---------------------------------------------------------------------------------
export function langBadge(lang){
  if(!lang) return null;
  const s=document.createElement('span'); s.className='langtag';
  s.textContent=LANG_NAMES[lang]||lang;
  return s;
}
const span=(cls,text)=>{ const s=document.createElement('span'); s.className=cls; if(text!=null) s.textContent=text; return s; };
/** Each ear's reading of the words here: what the translator was given, where it was given it. */
function readings(row){
  const by=new Map();
  for(const n of row.ends){
    const {ears={},ears_sent:sent={}}=J.rows[n-1]||{};
    for(const label of new Set([...Object.keys(ears),...Object.keys(sent)])){
      const l=by.get(label)||{label,text:[],sent:false}; by.set(label,l);
      l.text.push(label in sent?sent[label]:ears[label]); l.sent=l.sent||label in sent;
    }
  }
  return [...by.values()].map(l=>({...l,text:l.text.join(' ')}));
}
/** Its two cells, each written again only where it says something else: a selection stays, and a tooltip. */
function fill(d){
  const {row}=d, ears=readings(row), left=JSON.stringify([row.src,row.lang,ears]);
  if(left!==d.left){
    d.left=left;
    d.src.className='line src heard';
    const lb=langBadge(row.lang);                      // first, so that it stays in its corner as the text grows
    d.src.replaceChildren(...(lb?[lb]:[]));
    for(const s of row.src) d.src.append(s.waits ? span('prov',s.text) : s.text);    // dim until its translation is there
    for(const e of ears){                              // its text first, so that it reads word for word under Soniox's
      const l=span('ear kept'+(e.sent?' sent':'')); l.dataset.ear=e.label;
      l.append(span('et',e.text),span('etag',e.label+(e.sent?' · sent':'')));
      l.title=e.label+(e.sent?' — the translator was given exactly this beside Soniox’s text.'
        :' — what this recognizer heard here. Tagged sent: the translator was given exactly this.');
      d.src.appendChild(l);
    }
  }
  if(d.editing) return;                                // it is written again when that is over
  const voiced=!!caps.tts && voiceCan(shownLang) && row.tgt.some(t=>t.cap!=null || !t.draft && !t.err);
  const right=JSON.stringify([row.kind,row.note,row.tgt,row.tgt.map(t=>editable.has(t.cap)),voiced,shownLang]);
  if(right===d.right) return;
  d.right=right;
  const text=row.tgt.length>0, by=[...new Set(row.tgt.map(t=>t.by).filter(Boolean))];
  d.tgt.className='line tgt'+(text ? row.tgt.every(t=>t.err)?' err':'' : row.kind==='held'?' skip' : row.kind==='own'?' rest' : ' pending')
    +(row.tgt.some(t=>t.edited)?' edited':'')+(by.length?' hasby':'');
  d.tgt.textContent=text?'':row.note||'';
  if(voiced) d.tgt.appendChild(replayButton(d));                    // first, so that it stays in its corner as the text grows
  row.tgt.forEach((t,i)=>{
    if(i) d.tgt.append(' ');
    const s=span('cap'+(t.err?' err':'')+(editable.has(t.cap)?' editable':'')); s.dataset.i=i;
    let at=0;
    for(const m of t.marks||[]){ s.append(t.text.slice(at,m)); const v=span('vmark','♪'); v.title='The voice begins again here'; s.appendChild(v); at=m; }
    s.append(t.text.slice(at));
    d.tgt.appendChild(s);
  });
  if(by.length) d.tgt.appendChild(span('by',by.join(' + ')));       // who translated it (Router): faint, bottom right
}
const said=row=>row.tgt.filter(t=>!t.draft && !t.err).map(t=>t.text).join(' ');

// ---- what the page is told, beside the record's rows --------------------------------------------
export const keepClips=(cap,list)=>{ if(list && list.length) clips.set(cap,list); };
/** What the loudspeaker is on. The player has one of these for each clip: which row it is in is looked up as it
 *  is said, for a row may have been cut in two since. */
export const markOf=cap=>(from=0)=>({classList:{add:c=>{ saying={cap,from,cls:c}; mark(); }, remove:()=>{ if(saying?.cap===cap && saying.from===from) saying=null; mark(); }}});
let saying=null, marked=null;
const has=(t,cap,from)=>t.cap===cap && from>=t.from && (from<t.to || t.to===t.whole.length);
function mark(){
  const at=saying && drawn.findLast(d=>d.row.tgt.some(t=>has(t,saying.cap,saying.from))), el=at?at.tgt:null;
  if(marked && marked!==el) marked.classList.remove('speaking','spoken');
  if(el) for(const c of ['speaking','spoken']) el.classList.toggle(c,c===saying.cls);
  marked=el;
}
export function setLive(l){ live=l; }
export function setHeld(seq,note){ if(note) held.set(seq,note); else held.delete(seq); }
export function setRevised(seq,text){ revised.set(seq,{text,at:J.rows.findLast(j=>j && j.seq===seq)?.at}); }
export function setFixed(cap,text){ fixed.set(cap,text); }
export function setEditable(cap,on=true){ if(on) editable.add(cap); else editable.delete(cap); }
/** A translation as it comes, or what went wrong; null: its caption is there. */
export function setDraft(n,lang,text,err){
  drafts=drafts.filter(d=>d.n!==n || d.lang!==lang);
  if(text!=null) drafts.push({n,lang:lang||ownLang(J.rows[n-1]||{}),text,err:!!err});
}
export function hasDraft(n){ return drafts.filter(d=>d.n===n && !d.err).map(d=>d.lang); }
/** Nothing is shown of what came before row n: the transcript was cleared, or it is another one. */
export function empty(n=1){
  first=n; live=null; drafts=[];
  for(const m of [held,revised,fixed,clips,editable]) m.clear();
  drawn.length=0; transcript.textContent=''; saying=marked=null;
}
export function setFirst(n){ first=n; }
/** The language shown beside the Original. */
export function show(lang){ if(lang===shownLang) return false; shownLang=lang; draw(); return true; }

// ---- growing in --------------------------------------------------------------------------------
// Rows are prepended, so a new one displaces everything below it by its own height in a single frame. Grow it in
// from nothing instead: the rows below are pushed down over ~220ms by ordinary layout, which reads as a gentle nudge
// rather than a jump. fill:none, so a frameless (backgrounded) window just gets the end state. Deliberately margin,
// not height: the two-line floor is a min-height, and min-height wins over an animated height -- the row would sit
// pinned at the floor for the first half of the animation and then jump, which is the opposite of the point. A
// negative top margin collapses the row's contribution to the grid the same way, with nothing to override it. Skipped
// while the window is hidden (no frames to animate with, and an animation held at its first keyframe would leave the
// row collapsed); visibilitychange cancels any that were already in flight.
const reducedMotion=window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : {matches:false};
function nudgeIn(els){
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

// ---- Replay --------------------------------------------------------------------------------------
// A row's voice again: the clip that was said, kept as a Blob URL (no network, nothing to pay), or where there is
// none (Speak was off, or it failed) made now, by /speak. Never through the live queue.
function playSeq(urls,lang){
  const u=urls.shift(); if(!u) return;
  const a=new Audio(u); a.onended=a.onerror=()=>playSeq(urls,lang);
  playerFor(lang).applySink(a).finally(()=>a.play().catch(()=>{}));
}
const clipsOf=row=>row.tgt.flatMap(t=>(clips.get(t.cap)||[]).filter(c=>has(t,t.cap,c.from||0)));
function replayButton(d){
  const b=document.createElement('button'); b.className='replay'; b.textContent='▶';
  b.title='Replay speech';
  b.setAttribute('aria-label','Replay spoken translation');
  // What the voice said, where that is not what the row reads: far behind the speaker it says a line shorter.
  b.addEventListener('pointerenter',()=>{
    const spoken=clipsOf(d.row).map(c=>c.text).filter(Boolean).join(' ').trim();
    b.title='Replay speech'+(spoken && spoken!==said(d.row)?' (spoken: '+spoken+')':'');
  });
  b.onclick=async()=>{
    const mine=clipsOf(d.row), text=said(d.row), lang=shownLang;
    if(mine.length) return playSeq(mine.map(c=>c.u),lang);
    const say=()=>playerFor(lang).playB64(d.made.b64,d.made.mime);
    if(d.made?.text===text) return say();
    b.disabled=true;
    try{
      const r=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,target_lang:lang})});
      const x=await r.json();
      if(x.audio){ d.made={text,b64:x.audio,mime:x.mime}; say(); }
      else log('warn','replay: '+(x.error||'no audio'));
    }catch(e){ log('warn','replay failed: '+e.message); }
    finally{ b.disabled=false; }
  };
  return b;
}

// ---- a correction by hand -------------------------------------------------------------------------
// Cloud MT gets a name, a number or a turn of phrase wrong now and then. Rather than let the mistake stand on the
// wall, the operator clicks the words, sets them right and presses Enter: the server puts it everywhere the caption
// shows and in the record (transcript.edit). Only a translator's captions can be (editable). The Original never is:
// it is the record of what was said.
function edit(d,t,s){
  d.editing=true;
  const ta=document.createElement('textarea');
  ta.className='edit'; ta.value=t.text; ta.setAttribute('aria-label','Edit translation');
  s.replaceChildren(ta);
  const autosize=()=>{ ta.style.height='auto'; ta.style.height=ta.scrollHeight+'px'; };
  autosize(); ta.addEventListener('input',autosize);
  ta.focus();
  ta.setSelectionRange(ta.value.length,ta.value.length);     // cursor at end
  const finish=save=>{
    if(!d.editing) return;
    d.editing=false; d.right='';
    const val=ta.value.trim();
    if(save && val && val!==t.text){                        // the caption is the server's: all of it, where a row has a part
      const text=(t.whole.slice(0,t.from).trimEnd()+' '+val+' '+t.whole.slice(t.to).trimStart()).trim();
      fixed.set(t.cap,text);
      chan.cmd('transcript.edit',{cap:t.cap,text}).catch(e=>log('warn','edit: '+e.message));
    }
    draw(t.n);
  };
  ta.addEventListener('keydown',ev=>{
    if(ev.key==='Enter' && !ev.shiftKey){ ev.preventDefault(); finish(true); }
    else if(ev.key==='Escape'){ ev.preventDefault(); ev.stopPropagation(); finish(false); }
  });
  ta.addEventListener('blur',()=>finish(true));             // click away = commit
}
