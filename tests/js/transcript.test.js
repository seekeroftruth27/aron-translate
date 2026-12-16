// The page's end of the server's transcript (app/static/operator/transcript.js, aron/transcript.py):
// what it shows of the rows, the live row and the captions the engine decided, and what it keeps.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {mtDot, statusEl, streamDot, transcript} from '../../app/static/operator/dom.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {LAT, REASONS, RT} from '../../app/static/operator/latency.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import {J, jr} from '../../app/static/operator/record.js';
import * as T from '../../app/static/operator/transcript.js';
import * as listen from '../../app/static/operator/listen.js';
import * as P from '../../app/static/operator/player.js';
import * as H from '../../app/static/operator/health.js';

const S='session-2026-11-26_10-00-00';
let seq=0;
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const ev=(type,data)=>sock().say({type, seq:++seq, at:1, data});
const snap=(topic,data)=>sock().say({type:'snapshot', topic, seq:++seq, data});
const STATE={listening:true, session:S, client:'A', audio:true, direction:'ro', auto_flip:true, home:'', router:{},
             stream:{state:'live', text:'Soniox streaming connected'}};

before(()=>{
  Object.assign(caps,{stt_stream:true, tts:true, target_languages:['en','ro'], heard_languages:['en','ro']});
  document.getElementById('langBtn').dataset.want='en,ro'; L.buildLangMenus();
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
});
beforeEach(()=>{
  Object.assign(J,{id:S, started:1, rows:[]}); jr.id=S; jr.rows=[];
  transcript.textContent=''; T.srcRows.clear(); T.resetSegCount();
  caps.el_voice_mode=''; P.resetAudioTickets(); P.AU.q=[]; P.AU.el=null;
  ev('transcript.state', STATE);
});

// a row's cells as the operator sees them: [source|tentative tail, its class, the caption, its
// class, who translated it, each ear's line]
const text=el=>el.childNodes.filter(n=>n.nodeType===3).map(n=>n.nodeValue).join('').trim();
function cell(n){
  const j=J.rows[n-1], r=j&&T.srcRows.get(j.seq!=null?j.seq:'n'+j.n);
  if(!r) return null;
  const prov=r.el.querySelector('.prov'), by=r.tgtEl.querySelector('.by');
  return [text(r.el)+(prov?'|'+prov.textContent:''), r.el.className, text(r.tgtEl), r.tgtEl.className, by?by.textContent:'',
          r.el.querySelectorAll('.ear').map(e=>e.textContent)];
}
const row=j=>ev('transcript.row', {row:{n:1, seq:1, opened:5, ...j}, here:true});
// This page streaming, and the server's transcript naming it: the voice plays here.
async function streaming(){
  await listen.start(); await settle();
  const a=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
  a.up(); a.say({engine:true});
  ev('transcript.state', {...STATE, client:chan.client});
  return a;
}
const sent=()=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd');

test('a row, its live words and its caption', ()=>{
  row({});
  ev('transcript.live', {seq:1, text:' Una', tail:' zi'});
  assert.deepEqual(cell(1).slice(0,2), ['Una| zi', 'line src heard']);
  row({src:'Una zi', src_lang:'ro', heard:9, ears:{Gemini:'una zi'}});
  ev('transcript.caption', {cap:'s3', kind:'final', text:'One day', lang:'en', n:1, said:[1,2]});
  assert.deepEqual(cell(1), ['Una zi', 'line src heard', 'One day', 'line tgt', '', ['una ziGemini']]);
  assert.deepEqual([J.rows[0].src, JSON.parse(jr.rows[0]).src, T.seqCounter, T.segCount], ['Una zi', 'Una zi', 1, 1]);
  assert.ok(T.castSeq>=3);
  assert.ok(T.srcRows.get(1).tgtEl.querySelector('.replay'), 'Replay, voiced when pressed');
});

test('the Router names who translated, and a fix comes in place', ()=>{
  row({src:'Una'});
  ev('transcript.caption', {cap:'s1', kind:'final', text:'One', lang:'en', n:1, by:'gpt-6-sol', said:[]});
  ev('transcript.caption', {cap:'s1', kind:'fix', text:'One,', lang:'en', n:1});
  const c=cell(1);
  assert.deepEqual([c[2], c[4]], ['One,', 'gpt-6-sol']);
});

test('a spoken caption takes its ticket in order', async()=>{
  await streaming();
  row({src:'Una'});
  const next=P.AUQ.next;
  ev('transcript.caption', {cap:'s1', kind:'final', text:'One', lang:'en', n:1, said:[], voice:'v1.1'});
  assert.equal(P.AUQ.next, next+1);
  ev('voice.audio', {cap:'v1.1', i:0, data:Buffer.from('A').toString('base64'), last:true, text:'One'});
  assert.deepEqual(P.AU.q.map(x=>Buffer.from(x.buf).toString()), ['A']);      // heard on that ticket
  listen.stop();
});

test('a page watching another page\'s service plays no voice', ()=>{
  ev('transcript.state', {...STATE, client:'another page'});
  assert.ok(H.issues().some(i=>i.key==='watching'));
  row({src:'Una'});
  const next=P.AUQ.next;
  ev('transcript.caption', {cap:'s1', kind:'final', text:'One', lang:'en', n:1, said:[], voice:'v1.1'});
  ev('transcript.voice', {voice:'v2.1', cap:'s4', n:1, lang:'en', t:1234});
  ev('voice.audio', {cap:'v1.1', i:0, data:Buffer.from('A').toString('base64'), last:true, text:'One'});
  assert.deepEqual([P.AUQ.next, P.AU.q.length], [next, 0]);                // the room hears it once, from the other
  assert.ok(T.srcRows.get(1).tgtEl.querySelector('.replay'), 'Replay, here on request');
  ev('transcript.state', {...STATE, listening:false, audio:false});
  assert.ok(!H.issues().some(i=>i.key==='watching'));
});

test("a translator's batch as it comes", async()=>{
  await streaming();
  row({src:'Domnul este bun.', why:'translator'});
  const next=P.AUQ.next;
  ev('transcript.voice', {voice:'v2.1', cap:'s4', n:1, lang:'en', t:1234});
  assert.equal(P.AUQ.next, next+1);                                          // taken as the call goes
  ev('transcript.draft', {n:1, text:'The Lord is'});
  assert.equal(cell(1)[2], 'The Lord is');
  ev('transcript.caption', {cap:'s4', kind:'final', text:'The Lord is good.', lang:'en', n:1, said:[1], editable:true, voiced:true});
  assert.deepEqual([cell(1)[2], cell(1)[3], P.AUQ.next, T.srcRows.get(1).tgtEl._segId], ['The Lord is good.', 'line tgt editable', next+1, 's4']);
  listen.stop();
});

test('what went wrong, and an empty translation', ()=>{
  row({src:'Domnul este bun.', why:'translator'});
  ev('transcript.failed', {n:1, text:'⚠ translator stalled (4.0s) — resending…'});
  assert.deepEqual(cell(1).slice(2,4), ['⚠ translator stalled (4.0s) — resending…', 'line tgt err']);
  ev('transcript.caption', {cap:'s4', kind:'final', text:'', lang:'en', n:1, said:[], editable:false});
  assert.deepEqual(cell(1).slice(2,4), ['(empty)', 'line tgt']);
});

test('the words Soniox finalised, where wet ink sent others', ()=>{
  row({src:'Vorbesc foarte sincer.', why:'translator'});
  ev('transcript.revised', {seq:1, text:'Vorbesc foarte sincere.'});
  assert.equal(cell(1)[0], 'Vorbesc foarte sincere.');
});

test('editable after a reload', ()=>{
  snap('transcript', {state:{listening:true, session:S, client:'A', audio:true}, from:1, live:null, held:{},
                      rows:[{n:1, seq:1, src:'Una', tgt:'One', lang:'en', why:'translator'}], editable:{1:'s9'}});
  assert.deepEqual([cell(1)[3], T.srcRows.get(1).tgtEl._segId], ['line tgt editable', 's9']);
});

test("an edit is the server's to make", ()=>{
  row({src:'Domnul este bun.', why:'translator', tgt:'The Lord is goood.'});
  ev('transcript.caption', {cap:'s4', kind:'final', text:'The Lord is goood.', lang:'en', n:1, said:[], editable:true});
  const c=T.srcRows.get(1).tgtEl;
  c.click();                                              // as the operator does
  const ta=c.querySelector('textarea');
  ta.value='The Lord is good.';
  ta.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter'}));
  assert.deepEqual(sent().filter(m=>m.name==='transcript.edit').map(m=>m.args), [{cap:'s4', text:'The Lord is good.'}]);
  assert.deepEqual([J.rows[0].edits||null, text(c)], [null, 'The Lord is good.']);   // the record and the wall are the server's
});

test('a held row', ()=>{
  row({src:'Cântăm'});
  ev('transcript.held', {seq:1, note:'(music — not translated)'});
  assert.deepEqual(cell(1).slice(2,4), ['(music — not translated)', 'line tgt skip']);
  ev('transcript.held', {seq:1, note:''});                                      // its words are heard again by another stream
  assert.deepEqual(cell(1).slice(2,4), ['', 'line tgt pending']);
});

test('the ears that were sent', ()=>{
  row({src:'Una', ears:{Gemini:'una'}, ears_sent:{Gemini:'una…'}});
  assert.deepEqual(cell(1)[5], ['una…Gemini · sent']);
});

test("another session's rows are not shown", ()=>{
  ev('transcript.state', {listening:true, session:'session-2026-11-26_11-00-00', audio:true});
  row({src:'Una'});
  assert.deepEqual([J.rows.length, T.srcRows.size], [0, 0]);
});

test('the notes', ()=>{
  ev('transcript.note', {lat:['stt',300]});
  ev('transcript.note', {reason:'soniox'});
  ev('transcript.note', {light:['live','gpt answered']});
  assert.equal(LAT.stt.last, 300);
  assert.equal(REASONS.soniox, 1);
  assert.equal(mtDot.title, 'gpt answered');
});

test("the server's transcript replaces what the page showed", ()=>{
  J.rows=[{n:1,seq:1,src:'a',tgt:'A'},{n:2,seq:2,src:'b',tgt:'B, set right'}];
  transcript.appendChild(document.createElement('div'));
  snap('transcript', {state:{listening:true, session:S, audio:true}, from:2,
                      rows:[{n:2,seq:2,src:'b',tgt:'B'},{n:3,seq:3,src:'c'}], held:{3:'(music — not translated)'}, live:null});
  assert.deepEqual([transcript.childNodes.length, T.srcRows.size], [6, 2]);    // rows since the last Clear (a cell for each language), nothing before it
  assert.equal(cell(2)[2], 'B, set right');                                     // the newest copy the page has
  assert.deepEqual(cell(3).slice(2,4), ['(music — not translated)', 'line tgt skip']);
});

test('the panel keeps the newest rows; the record keeps them all', ()=>{
  const n=T.KEEP_ROWS+3;
  for(let i=1;i<=n;i++) ev('transcript.row', {row:{n:i, seq:i, src:'r'+i, tgt:'R'+i}, here:true});
  assert.deepEqual([transcript.childNodes.length, T.srcRows.size, J.rows.length], [3*T.KEEP_ROWS, T.KEEP_ROWS, n]);
  assert.equal(text(transcript.childNodes[0]), 'r'+n);                         // the newest at the top
  assert.equal(cell(3), null);                                                  // the oldest have left the panel
  ev('transcript.caption', {cap:'s3', kind:'final', text:'late', lang:'en', n:3});
  assert.equal(transcript.childNodes.length, 3*T.KEEP_ROWS);
  snap('transcript', {state:{listening:true, session:S, audio:true}, from:1, rows:[], held:{}, live:null});
  assert.deepEqual([transcript.childNodes.length, text(transcript.childNodes[0])], [3*T.KEEP_ROWS, 'r'+n]);
});

test("the server's state, while this page streams", async()=>{
  await listen.start(); await settle();
  const audio=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
  audio.up(); audio.say({engine:true});
  ev('transcript.state', {listening:true, session:S, audio:true, direction:'en', auto_flip:false, home:'ro', router:{checks:4, sent:1},
                          stream:{state:'reconnecting', text:'Captions have stopped: down. Reconnecting to Soniox, try 1'}});
  assert.deepEqual([L.activeSrc, L.autoFlip, L.homeLang, RT.checks, statusEl.textContent],
                   ['en', false, 'ro', 4, 'No captions: down. Reconnecting to Soniox, try 1']);
  ev('transcript.state', {listening:true, session:S, audio:true, stream:{state:'', text:'held'}});
  assert.equal(streamDot.title, 'Pipeline held — speaking');
  assert.equal(statusEl.textContent, '');
  // and it stops when the server did, for an idle session
  ev('transcript.state', {listening:false, session:S, audio:true, stopped:'idle'});
  assert.equal(listen.listening, false);
  assert.match(statusEl.textContent, /^Auto-stopped after 3 h with nothing captioned/);
});

test('and when nothing came in for twenty minutes', async()=>{
  await listen.start(); await settle();
  const audio=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
  audio.up(); audio.say({engine:true});
  ev('transcript.state', {listening:true, session:S, audio:true});
  assert.equal(listen.listening, true);
  ev('transcript.state', {listening:false, session:S, audio:true, stopped:'flat'});
  assert.equal(listen.listening, false);
  assert.equal(statusEl.textContent, 'Auto-stopped after 20 min with no sound.');
});

// What the server says was true when it said it: a language just ticked away, or Auto just turned
// on again, is not taken back from a message of before it heard (2026-12-15).
test('a state from before the server heard of a change is not taken back', async()=>{
  const was=L.langs.slice();
  Object.assign(caps,{target_languages:['en','ro','hu'], heard_languages:['en','ro','hu']});
  await streaming();
  try{
    L.setLangs(['en','hu']);
    const src=L.activeSrc;
    ev('transcript.state', {...STATE, client:chan.client, direction:'ro'});                    // Romanian: no longer ticked here
    assert.deepEqual([L.activeSrc, L.langs], [src, ['en','hu']]);
    ev('transcript.state', {...STATE, client:chan.client, direction:'hu', auto_flip:false});   // turned off there
    assert.deepEqual([L.activeSrc, L.autoFlip], ['hu', false]);
    document.getElementById('autoBtn').click();                                                // and on again here
    ev('transcript.state', {...STATE, client:chan.client, direction:'hu', auto_flip:false});   // on its way already
    assert.equal(L.autoFlip, true);
    ev('transcript.state', {...STATE, client:chan.client, direction:'hu', auto_flip:true});
    ev('transcript.state', {...STATE, client:chan.client, direction:'hu', auto_flip:false});   // another window's Swap, later
    assert.equal(L.autoFlip, false);
  }finally{
    L.savedAutoFlip(true); L.setLangs(was,{restart:false}); listen.stop();
    Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  }
});

// A language's own Soniox stream can put two captions in one row (aron/pipeline/sxlane.py). The
// server says what the cell reads: a page opened again knows the row's text, and not which caption
// is which, and a full stop taken off the second left the first out of the cell (2026-12-15).
test("a language's own stream: two captions in one row, side by side, each fixed by itself", ()=>{
  Object.assign(caps,{target_languages:['en','ro','hu'], heard_languages:['en','ro','hu']});
  const hu=()=>T.srcRows.get(1).cells.find(c=>c.dataset.lang==='hu');
  try{
    L.setLangs(['en','hu','ro'],{restart:false});
    row({src:'Good morning and welcome', src_lang:'en'});
    ev('transcript.caption', {cap:'s1', kind:'final', text:'Jó reggelt', lang:'hu', n:1, band:0, by:'Soniox'});
    ev('transcript.caption', {cap:'s2', kind:'final', text:'és üdvözöllek.', cell:'Jó reggelt és üdvözöllek.', lang:'hu', n:1, band:0, by:'Soniox'});
    assert.deepEqual([text(hu()), hu().querySelectorAll('.by').length], ['Jó reggelt és üdvözöllek.', 1]);
    ev('transcript.caption', {cap:'s1', kind:'fix', text:'Jó reggelt,', cell:'Jó reggelt, és üdvözöllek.', lang:'hu', n:1});
    assert.equal(text(hu()), 'Jó reggelt, és üdvözöllek.');
    // a cell filled from the record
    const was={n:1, seq:1, src:'Good morning and welcome', src_lang:'en', tgt:'Jó reggelt és üdvözöllek.', lang:'hu'};
    J.rows=[];
    snap('transcript', {state:{...STATE, direction:'en'}, from:1, held:{}, live:null, editable:{}, rows:[was]});
    ev('transcript.caption', {cap:'s2', kind:'fix', text:'és üdvözöllek', cell:'Jó reggelt, és üdvözöllek', lang:'hu', n:1});
    assert.equal(text(hu()), 'Jó reggelt, és üdvözöllek');
    ev('transcript.draft', {n:1, text:'Ülj', lang:'hu', band:0});                  // a translator's, for the rest of the row
    assert.equal(text(hu()), 'Jó reggelt és üdvözöllek. Ülj');
    ev('transcript.caption', {cap:'s3', kind:'final', text:'Üljetek le.', cell:'Jó reggelt, és üdvözöllek Üljetek le.', lang:'hu', n:1, band:0, by:'Soniox'});
    assert.equal(text(hu()), 'Jó reggelt, és üdvözöllek Üljetek le.');
  }finally{
    L.setLangs(['en','ro'],{restart:false});
    Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  }
});

// A language taken away as its last sentence is filed: "not a language of this service" went over the
// captions that were up, here and in each page opened after (2026-12-15).
test('why a row is not translated goes where it has no caption', ()=>{
  Object.assign(caps,{target_languages:['en','ro','hu'], heard_languages:['en','ro','hu']});
  const cells=()=>T.srcRows.get(1).cells.map(c=>[c.dataset.lang, text(c), c.className]);
  const note='(not a language of this service)', up={n:1, seq:1, src:'Guten Morgen', src_lang:'de', tgt:'Jó reggelt', lang:'hu', more:{ro:{tgt:'Bună dimineața', band:1}}};
  try{
    L.setLangs(['en','hu','ro'],{restart:false});
    ev('transcript.row', {row:{n:1, seq:1}, here:true});
    ev('transcript.row', {row:{...up, src:undefined}, here:true});
    ev('transcript.caption', {cap:'s1', kind:'final', text:'Jó reggelt', lang:'hu', n:1, band:0});
    ev('transcript.caption', {cap:'s2', kind:'final', text:'Bună dimineața', lang:'ro', n:1, band:1});
    ev('transcript.row', {row:up, here:true});
    ev('transcript.held', {seq:1, note});
    const want=[['en',note,'line tgt skip'], ['hu','Jó reggelt','line tgt'], ['ro','Bună dimineața','line tgt']];
    assert.deepEqual(cells(), want);
    J.rows=[];
    snap('transcript', {state:{...STATE, direction:'en'}, from:1, held:{1:note}, live:null, editable:{}, rows:[up]});
    assert.deepEqual(cells(), want);
    ev('transcript.held', {seq:1, note:''});                                       // its words are heard again
    assert.deepEqual(cells().map(c=>c[1]), ['', 'Jó reggelt', 'Bună dimineața']);
  }finally{
    L.setLangs(['en','ro'],{restart:false});
    Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  }
});

// Every row has a cell for each language, and the page shows the one whose tag is picked
// (lanes.js): a caption goes to its language's cell, and the language a row was spoken in rests.
test('three languages: a cell for each, each caption in its own, the one spoken resting', ()=>{
  Object.assign(caps,{target_languages:['en','ro','hu'], heard_languages:['en','ro','hu']});
  const head=document.getElementById('laneName'), now=document.getElementById('laneNow');
  const cells=n=>T.srcRows.get(n).cells.map(c=>[c.dataset.lang, text(c), c.className]);
  try{
    L.setLangs(['en','hu','ro'],{restart:false});
    row({src:'Good morning', src_lang:'en'});
    assert.equal(transcript.childNodes.length, 4);
    ev('transcript.draft', {n:1, text:'Bună', lang:'ro', band:1});
    assert.deepEqual(cells(1), [['en','','line tgt rest'], ['hu','','line tgt pending'], ['ro','Bună','line tgt']]);
    ev('transcript.caption', {cap:'s1', kind:'final', text:'Jó reggelt', lang:'hu', n:1, band:0, editable:true});
    ev('transcript.caption', {cap:'s2', kind:'final', text:'Bună dimineața', lang:'ro', n:1, band:1, editable:true});
    assert.deepEqual(cells(1).slice(1), [['hu','Jó reggelt','line tgt editable'], ['ro','Bună dimineața','line tgt editable']]);
    assert.deepEqual(T.srcRows.get(1).cells.slice(1).map(c=>[c._segId, c._tgtLang, !!c.querySelector('.langtag')]), [['s1','hu',false], ['s2','ro',false]]);
    assert.equal(T.segCount, 1);                                                  // a row's captions count once
    // one column shows: the tag picked
    N.setView('ro');
    assert.deepEqual([T.shownLang, text(head)], ['ro', 'ro']);
    // Hungarian spoken: its cells rest, and its column says so while it is shown
    ev('transcript.state', {...STATE, direction:'hu'});
    N.setView('hu');
    assert.deepEqual([L.activeSrc, text(head), text(now)], ['hu', 'hu', 'source']);
    ev('transcript.row', {row:{n:2, seq:2, src:'Jó reggelt', src_lang:'hu'}, here:true});
    ev('transcript.caption', {cap:'s3', kind:'final', text:'Good morning', lang:'en', n:2, band:0, editable:true});
    assert.deepEqual(cells(2), [['en','Good morning','line tgt editable'], ['hu','','line tgt rest'], ['ro','','line tgt pending']]);
    ev('transcript.row', {row:{n:3, seq:3, src:'♪'}, here:true});
    ev('transcript.held', {seq:3, note:'(music — not translated)'});
    assert.deepEqual(cells(3).map(c=>c.slice(1)), Array(3).fill(['(music — not translated)', 'line tgt skip']));   // whichever shows
    // the server's transcript: each row's own caption and its more, each in its language's cell
    J.rows=[];
    snap('transcript', {state:{...STATE, direction:'en'}, from:1, held:{}, live:null, editable:{1:'s1'}, editable_more:{1:{ro:'s2'}},
                        rows:[{n:1, seq:1, src:'Good morning', src_lang:'en', tgt:'Jó reggelt', lang:'hu', more:{ro:{tgt:'Bună dimineața', band:1}}}]});
    assert.deepEqual(cells(1), [['en','','line tgt rest'], ['hu','Jó reggelt','line tgt editable'], ['ro','Bună dimineața','line tgt editable']]);
    assert.deepEqual([T.srcRows.get(1).cells[2]._segId, T.srcRows.get(1).cells[2]._tgtLang], ['s2', 'ro']);
    // two languages: Hungarian's cells go; three again, and they come back from the record
    L.setLangs(['en','ro'],{restart:false});
    assert.deepEqual([transcript.childNodes.length, cells(1)], [3, [['en','','line tgt rest'], ['ro','Bună dimineața','line tgt editable']]]);
    L.setLangs(['en','hu','ro'],{restart:false});
    assert.deepEqual([transcript.childNodes.length, cells(1)[1]], [4, ['hu','Jó reggelt','line tgt']]);
  }finally{
    L.setLangs(['en','ro'],{restart:false});
    Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  }
});
