// The page's end of the server's transcript (app/static/operator/transcript.js and rows.js, aron/transcript.py):
// what it shows of the rows, the words being heard and the captions the engine decided, and what it keeps. Which
// words stand beside which is pairs.test.js's.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {statusEl, transcript} from '../../app/static/operator/dom.js';
import {chan} from '../../app/static/operator/chan.js';
import {plan, takeSettings} from '../../app/static/operator/settings.js';
import {caps} from '../../app/static/operator/caps.js';
import {LAT, REASONS, RT} from '../../app/static/operator/latency.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import '../../app/static/operator/status.js';
import {J} from '../../app/static/operator/record.js';
import * as T from '../../app/static/operator/transcript.js';
import * as R from '../../app/static/operator/rows.js';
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
  takeSettings({values:{langs:'en,ro'},plan:{voice:{languages:['en','ro']}}});
  L.buildLangMenus(); N.setView('en');
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
});
beforeEach(()=>{
  Object.assign(J,{id:S, started:1, rows:[]});
  R.empty(); T.resetSegCount();
  caps.el_voice_mode=''; P.resetAudioTickets(); P.AU.q=[]; P.AU.el=null;
  ev('transcript.state', STATE);
});

// The rows as the operator reads them, the newest first: [what was heard, the language shown, that cell's class].
const read=(el,of)=>el.childNodes.filter(n=>n.nodeType===3||of.some(c=>n.classList.contains(c))).map(n=>n.textContent).join('').trim();
const shown=()=>{ const out=[], kids=transcript.childNodes; for(let i=0;i<kids.length;i+=2) out.push([read(kids[i],['prov']),read(kids[i+1],['cap']),kids[i+1].className.replace(/^line tgt ?/,'')]); return out; };
const src=(i=0)=>transcript.childNodes[2*i], tgt=(i=0)=>transcript.childNodes[2*i+1];
/** A row of the record, its words 100 ms apart from n seconds on. */
const row=(j={},here=true)=>{ const n=j.n||1; ev('transcript.row', {row:{n, seq:n, opened:5, ...(j.src&&{at:j.src.split(' ').map((_,i)=>1000*n+100*i)}), ...j}, here}); };
/** A caption, as the server gives one: its row with it, then that it is there. It ends a row unless told otherwise. */
const caption=(j,c)=>{
  const text=c.text, mine=j.src?.split(' ').length||1, n=j.n||1, over=c.over!==false;
  const packet={cap:c.cap, of:[1000*n,1000*n+100*(mine-1)], len:text.length, ...(over&&{ends:[text.length]}), ...(c.by&&{by:c.by})};
  const {over:_,...told}=c, own=j.lang===undefined || j.lang===c.lang;
  row(own ? {...j,tgt:text,lang:c.lang,packets:[packet]} : {...j,more:{...j.more,[c.lang]:{tgt:text,packets:[packet]}}});
  ev('transcript.caption', {kind:'final', n, said:[], ...told});
};
// This page streaming, and the server's transcript naming it: the voice plays here.
async function streaming(){
  await listen.start(); await settle();
  const a=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
  a.up(); a.say({engine:true});
  ev('transcript.state', {...STATE, client:chan.client});
  return a;
}
const sent=()=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd');

test('the words being heard, and their caption', ()=>{
  row({}); assert.deepEqual(shown(), []);                                    // nothing is said yet
  ev('transcript.live', {seq:1, text:' Una', tail:' zi'});
  assert.deepEqual([shown(), src().querySelector('.prov').textContent], [[['Una zi','','pending']], 'Una zi']);       // dim: its translation is to come
  caption({src:'Una zi', src_lang:'ro', heard:9, ears:{Gemini:'una zi'}}, {cap:'s3', text:'One day', lang:'en', said:[1,2]});
  assert.deepEqual([shown(), src().querySelector('.prov'), src().querySelector('.ear').textContent, src().querySelector('.langtag').textContent],
                   [[['Una zi','One day','']], null, 'una ziGemini', 'ro']);
  assert.deepEqual([J.rows[0].src, J.rows[0].seq, T.segCount], ['Una zi', 1, 1]);
  assert.ok(tgt().querySelector('.replay'), 'Replay, voiced when pressed');
});

test('captions of one sentence are one row, and the next sentence is another', ()=>{
  caption({n:1, src:'If you love someone,', src_lang:'ro'}, {cap:'s1', text:'If you love,', lang:'en', over:false});
  caption({n:2, src:'you show the way.', src_lang:'ro'}, {cap:'s2', text:'you show it.', lang:'en'});
  row({n:3}); ev('transcript.live', {seq:3, text:' And then', tail:''});
  assert.deepEqual(shown(), [['And then','','pending'],['If you love someone, you show the way.','If you love, you show it.','']]);
  // The voice was cut at the comma after all: the row ends there.
  J.rows[0]._rev=1; row({...J.rows[0], packets:[{...J.rows[0].packets[0], ends:[12]}]});
  assert.deepEqual(shown().slice(1), [['you show the way.','you show it.',''],['If you love someone,','If you love,','']]);
});

test('Replay says the row again: its clip, or made now', async()=>{
  caption({src:'Una zi',src_lang:'ro'}, {cap:'s4',text:'One day',lang:'en'});
  await tgt().querySelector('.replay').onclick();
  const call=B.fetches.filter(c=>c.url==='/speak').at(-1);
  assert.deepEqual(JSON.parse(call.body),{text:'One day',target_lang:'en'});
  // Two rows of one caption: each has the clip that begins in it.
  const long={src:'Da. Una zi',src_lang:'ro',tgt:'Yes. One day',lang:'en',packets:[{cap:'s4',of:[1000,1200],len:12,ends:[4],mid:[[4,1000]]}]};
  row({...long,_rev:2}); assert.deepEqual(shown(), [['Una zi','One day',''],['Da.','Yes.','']]);
  R.keepClips('s4',[{u:'blob:yes',text:'Yes.',from:0},{u:'blob:day',text:'One day',from:5}]);
  for(const [i,u] of [[0,'blob:day'],[1,'blob:yes']]){
    const n=B.audio.length; await tgt(i).querySelector('.replay').onclick(); await settle();
    assert.deepEqual(B.audio.slice(n).map(a=>a.src), [u]);
  }
});

test('the row that the loudspeaker is on, though it was cut in two meanwhile', ()=>{
  const c=(...ends)=>({src:'If you love, you show',src_lang:'ro',tgt:'Dacă iubești, arăți',lang:'en',packets:[{cap:'s1',of:[1000,1100],len:8,ends:ends.slice(0,1)},{cap:'s2',of:[1200,1400],len:10}]});
  row({...c(),tgt:'If love, you show it'});
  const it=R.markOf('s2')(0); it.classList.add('speaking');
  assert.deepEqual(shown().map(r=>r[2]), ['speaking']);
  row({...c(8),tgt:'If love, you show it',_rev:2});
  assert.deepEqual(shown().map(r=>r.slice(1)), [['you show it','speaking'],['If love,','']]);
  R.markOf('s1')(0).classList.add('speaking'); assert.deepEqual(shown().map(r=>r[2]), ['','speaking']);
  it.classList.remove('speaking'); assert.deepEqual(shown().map(r=>r[2]), ['','speaking']);        // another is on by then
  P.unmarkVoices(); R.markOf('s1')(0).classList.remove('speaking'); assert.deepEqual(shown().map(r=>r[2]), ['','']);
});

test('the Router names who translated, and a fix comes in place', ()=>{
  caption({src:'Una'}, {cap:'s1', text:'One', lang:'en', by:'gpt-6-sol'});
  ev('transcript.caption', {cap:'s1', kind:'fix', text:'One,', lang:'en', n:1});
  assert.deepEqual([shown()[0][1], tgt().querySelector('.by').textContent], ['One,', 'gpt-6-sol']);
  caption({n:2, src:'zi', route:{sent:false}}, {cap:'s2', text:'day', lang:'en', by:'Soniox'});
  J.rows[0]._rev=1; row({...J.rows[0], packets:[{...J.rows[0].packets[0], ends:undefined}]});            // one row: both are named
  assert.deepEqual([shown()[0][1], tgt().querySelector('.by').textContent], ['One, day', 'gpt-6-sol + Soniox']);
});

test('a spoken caption takes its ticket in order', async()=>{
  await streaming();
  const next=P.AUQ.next;
  caption({src:'Una'}, {cap:'s1', text:'One', lang:'en', voice:'v1.1'});
  assert.equal(P.AUQ.next, next+1);
  ev('voice.audio', {cap:'v1.1', i:0, data:Buffer.from('A').toString('base64'), last:true, text:'One', from:0});
  assert.deepEqual(P.AU.q.map(x=>Buffer.from(x.buf).toString()), ['A']);      // heard on that ticket
  P.AU.q[0].el.classList.add('speaking'); assert.equal(shown()[0][2], 'speaking');
  listen.stop();
});

test('a page watching another page\'s service plays no voice', ()=>{
  ev('transcript.state', {...STATE, client:'another page'});
  assert.ok(H.issues().some(i=>i.key==='watching'));
  const next=P.AUQ.next;
  caption({src:'Una'}, {cap:'s1', text:'One', lang:'en', voice:'v1.1'});
  ev('transcript.voice', {voice:'v2.1', cap:'s4', n:1, lang:'en', t:1234});
  ev('voice.audio', {cap:'v1.1', i:0, data:Buffer.from('A').toString('base64'), last:true, text:'One'});
  assert.deepEqual([P.AUQ.next, P.AU.q.length], [next, 0]);                // the room hears it once, from the other
  assert.ok(tgt().querySelector('.replay'), 'Replay, here on request');
  ev('transcript.state', {...STATE, listening:false, audio:false});
  assert.ok(!H.issues().some(i=>i.key==='watching'));
});

test("a translator's batch as it comes", async()=>{
  await streaming();
  const j={src:'Domnul este bun.', src_lang:'ro', why:'translator'};
  row(j);
  const next=P.AUQ.next;
  ev('transcript.voice', {voice:'v2.1', cap:'s4', n:1, lang:'en', t:1234});
  assert.equal(P.AUQ.next, next+1);                                          // taken as the call goes
  ev('transcript.draft', {n:1, text:'The Lord is'});
  assert.deepEqual(shown(), [['Domnul este bun.','The Lord is','']]);
  assert.equal(tgt().querySelector('.replay'), null);
  caption(j, {cap:'s4', text:'The Lord is good.', lang:'en', said:[1], editable:true, voiced:true});
  assert.deepEqual([shown()[0][1], tgt().querySelectorAll('.cap').map(c=>c.className), P.AUQ.next], ['The Lord is good.', ['cap editable'], next+1]);
  listen.stop();
});

test('what went wrong, and an empty translation', ()=>{
  row({src:'Domnul este bun.', src_lang:'ro', why:'translator'});
  ev('transcript.failed', {n:1, text:'⚠ translator stalled (4.0s) — resending…'});
  assert.deepEqual(shown()[0].slice(1), ['⚠ translator stalled (4.0s) — resending…', 'err']);
  ev('transcript.caption', {cap:'s4', kind:'final', text:'', lang:'en', n:1, said:[], editable:false});
  assert.deepEqual(shown()[0].slice(1), ['(empty)', 'skip']);
});

test('the words Soniox finalised, where wet ink sent others', ()=>{
  row({src:'Vorbesc foarte sincer.', why:'translator'});
  ev('transcript.revised', {seq:1, text:'Vorbesc foarte sincere.'});
  assert.equal(shown()[0][0], 'Vorbesc foarte sincere.');
});

test('editable after a reload', ()=>{
  snap('transcript', {state:{listening:true, session:S, client:'A', audio:true}, from:1, live:null, held:{},
                      rows:[{n:1, seq:1, src:'Una', src_lang:'ro', tgt:'One', lang:'en', why:'translator', packets:[{cap:'s9',of:[0,0],len:3}]}], editable:{1:'s9'}});
  assert.equal(tgt().querySelector('.cap').className, 'cap editable');
});

test("an edit is the server's to make, and of the words that were clicked alone", ()=>{
  const j={src:'Da. Domnul este bun.', src_lang:'ro', why:'translator', lang:'en', tgt:'Yes. The Lord is goood.',
           packets:[{cap:'s4', of:[1000,1300], len:23, ends:[4,23], mid:[[4,1000]]}]};
  row(j); ev('transcript.caption', {cap:'s4', kind:'final', text:j.tgt, lang:'en', n:1, said:[], editable:true});
  assert.deepEqual(shown().map(r=>r[1]), ['The Lord is goood.','Yes.']);
  tgt().querySelector('.cap').click();                                          // as the operator does
  const ta=tgt().querySelector('textarea');
  assert.equal(ta.value, 'The Lord is goood.');
  ta.value='The Lord is good.';
  row({...j, _rev:2});                                                          // what else changes meanwhile takes nothing from their hands
  assert.equal(tgt().querySelector('textarea'), ta);
  ta.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter'}));
  assert.deepEqual(sent().filter(m=>m.name==='transcript.edit').map(m=>m.args), [{cap:'s4', text:'Yes. The Lord is good.'}]);
  assert.deepEqual([J.rows[0].edits||null, shown().map(r=>r[1])], [null, ['The Lord is good.','Yes.']]);   // the record and the wall are the server's
  tgt(1).querySelector('.cap').click(); tgt(1).querySelector('textarea').value='No.';
  tgt(1).querySelector('textarea').dispatchEvent(new KeyboardEvent('keydown', {key:'Escape'}));
  assert.equal(shown()[1][1], 'Yes.');
});

test('a held row', ()=>{
  row({src:'Cântăm'});
  ev('transcript.held', {seq:1, note:'(music — not translated)'});
  assert.deepEqual(shown()[0].slice(1), ['(music — not translated)', 'skip']);
  ev('transcript.held', {seq:1, note:''});                                      // its words are heard again by another stream
  assert.deepEqual(shown()[0].slice(1), ['', 'pending']);
});

test('the ears that were sent', ()=>{
  row({src:'Una', ears:{Gemini:'una'}, ears_sent:{Gemini:'una…'}});
  assert.deepEqual(src().querySelectorAll('.ear').map(e=>[e.textContent,e.className]), [['una…Gemini · sent','ear kept sent']]);
});

test("a watcher follows the active service", ()=>{
  ev('transcript.state', {listening:true, session:'session-2026-11-26_11-00-00', audio:true});
  row({src:'Una'});
  assert.deepEqual([J.rows.length, shown().length], [1, 1]);
});

test('the notes', ()=>{
  ev('status.latency',{stages:{stt:{last:300,avg:300,n:1}},reasons:{soniox:1},words:{},window:30,
                       cache:{model:'example',n:2,hits:1,reported:2,last:{state:'hit',read:400,prompt:600}}});
  assert.equal(LAT.stt.last, 300);
  assert.equal(REASONS.soniox, 1);
  plan.keys={soniox:['stt'], openai:['llm']};
  ev('transcript.note', {light:['error','no answer']});                         // on the chip of whose key it is (lights.test.js)
  assert.match(document.querySelectorAll('.lights .pill')[1].title, /Translator.*no answer/);
});

test("the server's transcript replaces what the page showed", ()=>{
  J.rows=[{n:1,seq:1,src:'a.',tgt:'A.'},{n:2,seq:2,src:'b.',src_lang:'ro',tgt:'B, set right.'}];
  transcript.appendChild(document.createElement('div'));
  const state={listening:true, session:S, audio:true};
  snap('transcript', {state, from:2, rows:[{n:2,seq:2,src:'b.',src_lang:'ro',tgt:'B.'},{n:3,seq:3,src:'c'}], held:{3:'(music — not translated)'}, live:null});
  assert.deepEqual(shown(), [['c','(music — not translated)','skip'],['b.','B, set right.','']]);     // since the last Clear, and nothing before it; the newest copy the page has
  T.engView({from:2,rows:[{n:2,seq:2,src:'b.',src_lang:'ro',tgt:'B, revised on the server.',_rev:3}],held:{3:'(music — not translated)'},live:{seq:4,text:' and',tail:''}});
  assert.deepEqual(shown().map(r=>r[1]), ['(music — not translated)','B, revised on the server.']);      // row 4 is not told yet
});

test('cleared: what is said goes on in a row of its own', ()=>{
  caption({src:'Una.',src_lang:'ro'}, {cap:'s1',text:'One.',lang:'en'});
  document.getElementById('clear').click();
  assert.deepEqual([shown(), J.rows.length], [[], 1]);
  row({src:'Una.',src_lang:'ro',tgt:'One.',lang:'en',voice:{end:900},_rev:3}, false);                    // its voice's times, for the record
  row({n:2,src:'Doi',src_lang:'ro'});
  assert.deepEqual(shown(), [['Doi','','pending']]);
});

test('cleared in another window it is cleared here', ()=>{
  caption({src:'Una.',src_lang:'ro'}, {cap:'s1',text:'One.',lang:'en'}); row({n:2,src:'Doi',src_lang:'ro'});
  ev('transcript.state', {...STATE, from:1}); assert.equal(shown().length, 2);
  ev('transcript.state', {...STATE, from:3}); assert.deepEqual([shown(), J.rows.length], [[], 2]);
  row({n:3,src:'Trei',src_lang:'ro'}); ev('transcript.state', {...STATE, from:3}); assert.deepEqual(shown(), [['Trei','','pending']]);
});

test('the panel keeps the newest rows; the record keeps them all', ()=>{
  const n=R.KEEP_ROWS+3, r=i=>({n:i, seq:i, src:'r'+i+'.', src_lang:'ro', tgt:'R'+i+'.', lang:'en', at:[9*i], packets:[{cap:'s'+i,of:[9*i,9*i],len:String(i).length+2,ends:[String(i).length+2]}]});
  for(let i=1;i<=n;i++) ev('transcript.row', {row:r(i), here:true});
  assert.deepEqual([shown().length, J.rows.length, shown()[0], shown().at(-1)[0]], [R.KEEP_ROWS, n, ['r'+n+'.','R'+n+'.',''], 'r4.']);
  ev('transcript.caption', {cap:'s3', kind:'final', text:'late', lang:'en', n:3});
  assert.equal(shown().length, R.KEEP_ROWS);
  snap('transcript', {state:{listening:true, session:S, audio:true}, from:1, rows:[], held:{}, live:null});
  assert.deepEqual([shown().length, shown()[0][0]], [R.KEEP_ROWS, 'r'+n+'.']);
});

test('a row is written again only where it says something else', ()=>{
  for(let i=1;i<=20;i++) caption({n:i, src:'Una zi.', src_lang:'ro'}, {cap:'s'+i, text:'One day.', lang:'en'});
  const kids=transcript.childNodes.slice(), inside=kids.map(k=>k.firstChild);
  row({...J.rows[2], voice:{end:1}, _rev:2}); caption({n:21, src:'Da.', src_lang:'ro'}, {cap:'s21', text:'Yes.', lang:'en'});
  assert.deepEqual([transcript.childNodes.length, transcript.childNodes.slice(2).every((k,i)=>k===kids[i] && k.firstChild===inside[i])], [42, true]);
});

test("the server's state, while this page streams", async()=>{
  await listen.start(); await settle();
  const audio=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
  audio.up(); audio.say({engine:true});
  ev('transcript.state', {listening:true, session:S, audio:true, direction:'en', auto_flip:false, home:'ro', router:{checks:4, sent:1},
                          stream:{state:'reconnecting', text:'Captions have stopped: down. Reconnecting to Soniox, try 1'}});
  assert.deepEqual([L.activeSrc, RT.checks, statusEl.textContent],
                   ['en', 4, 'No captions: down. Reconnecting to Soniox, try 1']);
  ev('transcript.state', {listening:true, session:S, audio:true, stream:{state:'', text:'held'}});
  assert.match(document.querySelector('.lights .pill').title, /Pipeline held — speaking/);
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
test('source readings outside the targets are shown without changing the selection',()=>{
  const before=L.langs.slice();
  ev('transcript.state',{...STATE,direction:'hu',pending:true,bands:before});
  assert.equal(L.activeSrc,'hu');
  assert.equal(document.getElementById('pendingTargets').hidden,false);
  assert.deepEqual(L.langs,before);
  ev('transcript.state',{...STATE,direction:'en',pending:false,bands:['ro']});
  assert.equal(document.getElementById('pendingTargets').hidden,true);
  assert.deepEqual(L.langs,before);
});

// Three languages: one shows beside the Original, the one whose tag is picked (lanes.js), and the rows are cut as its
// captions have them.
test('another tag: the same words, and the rows of its language', ()=>{
  Object.assign(caps,{target_languages:['en','ro','hu'], heard_languages:['en','ro','hu']});
  const head=document.getElementById('laneName'), now=document.getElementById('laneNow'), name=el=>read(el,[]);
  try{
    L.setLangs(['en','hu','ro'],{restart:false}); plan.out={web:true,text:['en','hu','ro'],speech:[]};
    const p=(cap,a,b,text,...ends)=>({cap,of:[a,b],len:text.length,...(ends.length&&{ends})});
    const j={src:'Good morning to you all. Welcome', src_lang:'en', at:[1000,1100,1200,1300,1400,2000], lang:'hu', tgt:'Jó reggelt mindenkinek. Üdv', band:0,
             packets:[p('s1',1000,1400,'Jó reggelt mindenkinek.',23),p('s3',2000,2000,'Üdv')],
             more:{ro:{tgt:'Bună dimineața tuturor și bun venit',band:1,packets:[p('s2',1000,2000,'Bună dimineața tuturor și bun venit')]}}};
    row(j);
    for(const [cap,text,lang,band] of [['s1','Jó reggelt mindenkinek.','hu',0],['s2','Bună dimineața tuturor și bun venit','ro',1]])
      ev('transcript.caption', {cap, kind:'final', text, lang, n:1, band, editable:true});
    assert.equal(T.segCount, 1);                                                  // a row's captions count once
    N.setView('hu'); assert.deepEqual(shown(), [['Welcome','Üdv',''],['Good morning to you all.','Jó reggelt mindenkinek.','']]);
    N.setView('ro'); assert.deepEqual(shown(), [['Good morning to you all. Welcome','Bună dimineața tuturor și bun venit','']]);
    assert.deepEqual([R.shownLang, name(head), tgt().querySelector('.cap').className], ['ro', 'ro', 'cap editable']);
    N.setView('en'); assert.deepEqual(shown().map(r=>r[2]), ['rest','rest']);       // it was said in English
    // Hungarian spoken: its column says so while it is shown
    ev('transcript.state', {...STATE, direction:'hu'});
    N.setView('hu');
    assert.deepEqual([L.activeSrc, name(head), name(now)], ['hu', 'hu', 'source']);
    ev('transcript.row', {row:{n:2, seq:2, src:'Jó reggelt.', src_lang:'hu', at:[3000,3100]}, here:true});
    assert.deepEqual(shown()[0], ['Jó reggelt.','','rest']);
    ev('transcript.draft', {n:2, text:'Hei', lang:'ro', band:1}); assert.equal(shown()[0][1], '');      // another column's
    N.setView('ro'); assert.deepEqual(shown()[0], ['Jó reggelt.','Hei','']);
    ev('transcript.row', {row:{n:3, seq:3, src:'♪ la', at:[4000,4000]}, here:true}); ev('transcript.held', {seq:3, note:'(music — not translated)'});
    for(const lang of ['en','hu','ro']){ N.setView(lang); assert.deepEqual(shown()[0].slice(1), ['(music — not translated)','skip']); }
    // the server's transcript again: whose captions may be corrected
    snap('transcript', {state:{...STATE, direction:'en'}, from:1, held:{}, live:null, editable:{}, editable_more:{1:{ro:'s2'}}, rows:[]});
    assert.equal(tgt(2).querySelector('.cap').className, 'cap editable');
    N.setView('hu'); assert.equal(tgt(2).querySelector('.cap').className, 'cap');
    // The language shown is taken away: another is.
    L.setLangs(['en','ro'],{restart:false});
    assert.deepEqual([R.shownLang, shown().at(-1)[2]], ['en','rest']);
  }finally{
    L.setLangs(['en','ro'],{restart:false}); N.setView('en');
    Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  }
});

// A language's own stream may be ahead of the Original, whose words come a moment later.
test('a caption before its words', ()=>{
  row({}); row({lang:'en', tgt:'One day.', packets:[{cap:'s1',of:[1000,1100],len:8,ends:[8]}]});
  assert.deepEqual(shown(), [['','One day.','']]);
  ev('transcript.live', {seq:1, text:' Una zi. Da', tail:'', at:[1000,1100,2000]});
  assert.deepEqual(shown(), [['Da','','pending'],['Una zi.','One day.','']]);
});
