// The captions as they come (aron/transcript.py), the newest first: the translation, and under it
// what was said. Where neither of the two languages is spoken, a guest's own, both are written and
// a row has two lines. The server decides every one of them; this list shows them, and the room's
// own is the projector's.
import {$, el, tip} from './dom.js';
import {nameOf, onSettings, pair} from './settings.js';
import {chan} from '../shared/chan.js';
import {epochNow} from '../shared/clock.js';
import {listening} from '../shared/capture.js';
import {adoptSession, forgetSession, J, keepRow, log, page as record} from '../shared/record.js';
import {clearSpeaking} from '../shared/player.js';

const KEEP=300;                                  // rows in the list; the record keeps them all
export let here=null;                            // the server's transcript, as last told
const list=$('transcript'), rows=new Map();
const key=j=>j.seq!=null?j.seq:'n'+j.n;
const showing=()=>!!here && !!here.session && here.session===J.id;
/** The voice is this page's to play, and its captions this page's to time: it is the one that listens. */
export const ours=()=>listening && !!here && here.client===chan.client;

// A row's parts. Its translation is there from the start, empty, so nothing jumps as it comes.
function make(j){
  const r={j, el:el('article','row live'), or:el('p','or'), lines:[]};
  r.or.dir='auto'; r.el.append(r.or); add(r);
  rows.set(key(j),r);
  return r;
}
function add(r,first){
  const l={lang:'', lg:el('span','lg'), tr:el('p','tr wait')}, at=first?r.el.firstChild:r.or;
  l.tr.dir='auto';                               // Arabic and Hebrew are read from the right
  r.el.insertBefore(l.lg,at); r.el.insertBefore(l.tr,at);
  r.lines.push(l);
  return l;
}
/** The row's line in a language: its first until that has one, or where none is named. */
function lineIn(r,lang){
  if(!lang) return r.lines[0];
  const l=r.lines.find(x=>x.lang===lang)||r.lines.find(x=>!x.lang)||add(r,lang===pair()[0]);
  if(!l.lang){ l.lang=lang; l.lg.textContent=lang.split('-')[0]; l.lg.title=nameOf(lang); colour(l); }
  return l;
}
const colour=l=>{ const i=pair().indexOf(l.lang); l.lg.className='lg'+(i===0?' a':i===1?' b':''); };
function rowOf(j){
  let r=rows.get(key(j));
  if(!r){
    r=make(j); list.insertBefore(r.el,list.firstChild);
    while(rows.size>KEEP){ const [k,old]=rows.entries().next().value; old.el.remove(); rows.delete(k); }
    bare();
  }
  return r;
}
const byN=n=>{ const j=J.rows[n-1]; return j&&j.n?rows.get(key(j))||null:null; };
function heard(r,j){
  r.j=j;
  if(!j.src) return;
  r.or.textContent=j.src; r.or.lang=j.src_lang||''; r.el.classList.remove('live');
}
function translated(r,text,lang,by){
  const {tr}=lineIn(r,lang);
  tr.className='tr'+(tr.classList.contains('speaking')?' speaking':''); tr.textContent=text; tr.lang=lang||'';
  tr.title=by?'Translated by '+by:'';
  return tr;
}
function note(r,text){
  const {tr}=r.lines[0];
  if(tr.textContent && !tr.classList.contains('note')) return;           // it has a translation: that stands
  tr.className='tr '+(text?'note':'wait'); tr.textContent=text;
}
onSettings(()=>{ for(const r of rows.values()) for(const l of r.lines) if(l.lang) colour(l); });
/** The steps to begin with, while there is nothing else to show. */
function bare(){ $('empty').hidden=rows.size>0; }

// ---- what the server says -------------------------------------------------------------------
chan.on('transcript.row',d=>{
  if(!showing()) return;
  keepRow(d.row);
  if(d.here) heard(rowOf(d.row),d.row);
});
chan.on('transcript.live',d=>{
  const r=showing() && rows.get(d.seq); if(!r) return;
  r.or.textContent=d.text;
  if(d.tail) r.or.append(el('span','tail',d.tail));            // the words Soniox may still change
});
chan.on('transcript.held',d=>{ const r=showing() && rows.get(d.seq); if(r) note(r,d.note); });
chan.on('transcript.revised',d=>{ const r=showing() && rows.get(d.seq); if(r) r.or.textContent=d.text; });
chan.on('transcript.draft',d=>{ const r=showing() && byN(d.n); if(r) translated(r,d.text,d.lang); });
chan.on('transcript.failed',d=>{
  const r=showing() && byN(d.n), tr=r && lineIn(r,d.lang).tr;
  if(tr && !tr.textContent){ tr.className='tr err'; tr.textContent=d.text; }
});
const readers=[];
/** fn(caption, its translation's element or null) at every finished caption. */
export function onCaption(fn){ readers.push(fn); }
chan.on('transcript.caption',c=>{
  if(!showing()) return;
  const r=byN(c.n), text=c.cell||c.text; let line=null;
  if(c.kind!=='final'){ if(r && text) lineIn(r,c.lang).tr.textContent=text; return; }      // a join between two captions set right
  if(r){ if(text) line=translated(r,text,c.lang,c.by); else note(r,'(nothing to translate)'); }
  if(!c.band && ours()) chan.sensor('caption.received',{cap:c.cap,at:epochNow()});
  for(const fn of readers) fn(c,line);
});
/** The translation of row n in that language, for the voice to mark while it is read. */
export const lineOf=(n,lang)=>{ const r=byN(n); return r?lineIn(r,lang).tr:null; };

chan.on('snapshot:transcript',d=>{ told(d.state); if(showing()) view(d); });
chan.on('transcript.state',told);
// The list as the server has it, in place of what this page showed.
function view(d){
  for(const row of d.rows){
    const had=J.rows[row.n-1];
    if(!had?.n || (row._rev||0)>(had._rev||0)) keepRow(row);
  }
  fill(J.rows.slice(Math.max(0,d.from-1)),d.live);
  for(const [seq,why] of Object.entries(d.held||{})){ const r=rows.get(+seq); if(r) note(r,why); }
  const r=d.live && rows.get(d.live.seq);
  if(r && !r.j.src) r.or.textContent=d.live.text+(d.live.tail||'');
}
// A row with no words was being spoken when the server stopped: it is shown only while it is spoken.
function fill(js,live){
  clear();
  for(const j of js.filter(j=>j && j.n && (j.src || j.tgt || live && j.seq===live.seq)).slice(-KEEP)){
    const r=rowOf(j); heard(r,j);
    if(j.tgt) translated(r,j.tgt,j.lang,j.route?j.by:'');
    for(const [lang,m] of Object.entries(j.more||{})) if(m.tgt) translated(r,m.tgt,lang,m.route?m.by:'');
  }
}
function clear(){ list.replaceChildren(); rows.clear(); clearSpeaking(); bare(); }
record.anew=clear;

const watchers=[];
/** fn(state) as the server's transcript changes: which language is spoken, who listens. */
export function onState(fn){ watchers.push(fn); }
function told(s){
  here=s;
  if(s.session && s.listening && s.audio) adoptSession(s);
  for(const fn of watchers) fn(s);
}

$('clear').addEventListener('click',()=>{
  chan.cmd('transcript.clear',{}).then(()=>{ clear(); log('info','captions cleared'); },e=>tip('Not cleared: '+e.message+'.'));
});

// ---- a page opened again ----------------------------------------------------------------------
// The server offers the last service's rows for 20 minutes after its page went away.
export async function resume(){
  if(J.started) return;
  let rec; try{ rec=await (await fetch('/session/resume',{cache:'no-store'})).json(); }catch{ return; }
  if(J.started || !rec || !rec.id || !Array.isArray(rec.rows) || !rec.rows.length) return;      // Start won
  J.id=rec.id; J.started=rec.started||Date.now(); J.rows=rec.rows;
  fill(rec.rows.slice(rec.cleared_rows||0));
  const at=new Date(J.started).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});
  $('resume').firstElementChild.textContent='The service from '+at+' is still here. Start carries on with it.';
  $('resume').hidden=false;
  log('ok','resumed the service from '+at);
}
export const resumed=()=>{ $('resume').hidden=true; };
/** The next Start is a new service, and the list begins empty. The last one is kept on this computer. */
export function fresh(){ forgetSession(); clear(); resumed(); log('info','started fresh'); }
$('fresh').addEventListener('click',fresh);
