// The last mark on the wall (app/static/projector/main.js, fill()): whether a sentence is over the next
// words tell, and the server sets the mark just before they go up. Until then it has its place and is not
// seen, so nothing that was read changes.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {B, Elem, ROOT, loadMarkup, settle, tick} from './browser.js';

const rows=()=>document.getElementById('capRows');
Object.defineProperty(Elem.prototype,'offsetHeight',{configurable:true,get(){ return this===rows()?30:0; }});
Elem.prototype.animate=()=>{};
let seq=0;
const sock=()=>B.sockets.at(-1), ev=(type,data)=>sock().say({type,seq:++seq,at:1,data});
const caption=(cap,text,final=true,lang='en')=>ev('wall.caption',{cap,text,final,lang});
const pace=(mark_waits=true)=>ev('wall.pace',{wps:8,lines:3,...(mark_waits==null?{}:{mark_waits})});
/** What can be read, and what stands there: the two differ by the marks that wait. */
const plain=t=>t.replace(/\u2060/g,'').trim(), there=()=>plain(rows().textContent);
const seen=()=>{ const read=n=>n.nodeType===3?n.nodeValue:n.classList.contains('late')?'':n.childNodes.map(read).join(''); return plain(read(rows())); };
/** Time passes in small steps; each state of the wall that was read, once. */
let read=[];
const run=ms=>{ for(let t=0;t<ms;t+=20){ tick(20); if(B.t%2000<20) sock().say({type:'ping'}); const s=seen(); if(s!==read.at(-1)) read.push(s); } };

before(async()=>{
  globalThis.BroadcastChannel=undefined;
  globalThis.matchMedia=()=>({matches:false});
  B.answer=url=>url.startsWith('/caps')?{projector_socket:true,projector_lines:3}:undefined;
  loadMarkup(path.join(ROOT,'app','projector.html'));
  await import('../../app/static/projector/main.js');
  await settle(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'view'});
  sock().say({type:'snapshot',topic:'wall',seq:++seq,data:{epoch:1,rev:1,segs:[],pace:{wps:8,lines:3,mark_waits:true}}});
});
beforeEach(()=>{ ev('wall.clear',{epoch:seq}); pace(); read=[]; });

test('it comes with the next words, and only the one that stays was ever read', ()=>{
  caption('s1','He gave them bread, and wine.'); run(3000);
  assert.deepEqual([seen(),there()], ['He gave them bread, and wine','He gave them bread, and wine.']);      // the comma inside has its next word
  caption('s1','He gave them bread, and wine,'); caption('s2','so that none went hungry.'); run(2000);
  assert.deepEqual([seen(),there()], ['He gave them bread, and wine, so that none went hungry','He gave them bread, and wine, so that none went hungry.']);
  assert.ok(!read.some(s=>s.includes('wine.')), read.join(' | '));
});

test('set right after the next caption is up, in the same moment, it is not read either', ()=>{
  caption('s1','He gave them bread.'); run(2000);
  caption('s2','so that none went hungry.'); caption('s1','He gave them bread'); run(2000);                 // a small letter: the stop comes off
  assert.equal(seen(), 'He gave them bread so that none went hungry');
  assert.ok(!read.some(s=>s.includes('bread.')), read.join(' | '));
});

test('no longer than six seconds, three for a question', ()=>{
  for(const [text,ms] of [['He gave them bread.',6000],['Who gave them bread?',3000],['He said: “Take, eat.”',6000],['“Who is he?”',3000]]){
    ev('wall.clear',{epoch:seq}); caption('s1',text); run(1000);
    const bare=text.replace(/[.?”]+$/,''); assert.equal(seen(), bare);
    run(ms-1500); assert.equal(seen(), bare, 'too soon');
    run(1500); assert.equal(seen(), text);
  }
  caption('s1','“Who was he?”'); run(100);                                 // set right by hand: what was read once is not hidden again
  assert.equal(seen(), '“Who was he?”');
});

test('a mark that is a word of its own waits too, and one before it', ()=>{
  caption('s1','Où es-tu ?',true,'fr'); run(1500); assert.deepEqual([seen(),there()], ['Où es-tu','Où es-tu ?']);
  caption('s2','Il dit :',true,'fr'); run(1500); assert.equal(seen(), 'Où es-tu ? Il dit');
  caption('s3','« Me voici. »',true,'fr'); run(1500); assert.equal(seen(), 'Où es-tu ? Il dit : « Me voici');
  caption('s4','Et il vint.',true,'fr'); run(1500); assert.equal(seen(), 'Où es-tu ? Il dit : « Me voici. » Et il vint');
});

test('as a caption grows, a mark is there with the word after it', ()=>{
  caption('s1','He gave them bread,',false); run(1500); assert.equal(seen(), 'He gave them bread');
  caption('s1','He gave them bread, and wine.'); run(1500); assert.equal(seen(), 'He gave them bread, and wine');
  caption('s1','He gave them bread, and fish.'); run(200); assert.equal(seen(), 'He gave them bread, and fish');     // still waiting, and set right
});

test('where the marks stay as they come, none waits', ()=>{
  caption('s1','He gave them bread.'); run(1500); assert.equal(seen(), 'He gave them bread');
  pace(false); run(100); assert.equal(seen(), 'He gave them bread.');
  caption('s2','And wine.'); run(1500); assert.equal(seen(), 'He gave them bread. And wine.');
  assert.equal(rows().querySelectorAll('i.late').length, 0);
});

test('Clear leaves nothing behind', ()=>{
  caption('s1','He gave them bread.'); run(1500); ev('wall.clear',{epoch:seq}); run(100); assert.equal(there(), '');
  caption('s9','And wine.'); run(5000); assert.equal(seen(), 'And wine');
  run(2000); assert.equal(seen(), 'And wine.');
});
