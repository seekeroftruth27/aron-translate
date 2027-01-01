// The wall (app/projector.html, app/static/projector/main.js): the words of the captions in one
// paragraph, languages sharing its lines unless the operator has it otherwise, and nothing put back that has scrolled off.
// The stand-in browser lays nothing out, so a line here is six words.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {B, Elem, ROOT, loadMarkup, settle, tick} from './browser.js';

const LINE=30, WIDE=6, rows=()=>document.getElementById('capRows');
/** Each word's line: six to a line, and each paragraph from a line of its own. */
function lines(){
  const at=new Map(); let n=0;
  for(const p of rows().children){ p.children.forEach((w,i)=>at.set(w,n+Math.floor(i/WIDE))); n+=Math.ceil(p.children.length/WIDE); }
  return {at,n};
}
Object.defineProperties(Elem.prototype,{
  offsetTop:{configurable:true,get(){ return (lines().at.get(this)||0)*LINE; }},
  offsetHeight:{configurable:true,get(){ return this===rows()?lines().n*LINE:0; }},
});
let seq=0;
const sock=()=>B.sockets.at(-1), ev=(type,data)=>sock().say({type,seq:++seq,at:1,data});
const caption=(cap,text,lang,final=true)=>ev('wall.caption',{cap,text,final,...(lang?{lang}:{})});
/** Time for the wall to type what it has, the server there all the while. */
const typed=async()=>{ for(let i=0;i<60;i++){ tick(250); if(i%8===0) sock().say({type:'ping'}); } await settle(); };
const words=el=>[...el.querySelectorAll('.w')].filter(w=>!w.classList.contains('exit')).map(w=>w.textContent.trim());
const wall=()=>rows().children.filter(p=>words(p).length).map(p=>[p.lang,p.dir,words(p).join(' ')]);
const say=n=>Array.from({length:n},(_,i)=>'w'+(i+1)).join(' ');

before(async()=>{
  globalThis.BroadcastChannel=undefined;
  globalThis.matchMedia=q=>({matches:/reduced-motion/.test(q)});          // the words are set, not eased
  B.answer=url=>url.startsWith('/caps')?{projector_socket:true,projector_lines:3}:undefined;
  loadMarkup(path.join(ROOT,'app','projector.html'));
  await import('../../app/static/projector/main.js');
  await settle(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'view'});
  sock().say({type:'snapshot',topic:'wall',seq:++seq,data:{epoch:1,rev:1,segs:[],pace:{wps:8,lines:3}}});
});
beforeEach(()=>ev('wall.clear',{epoch:seq}));

test('one paragraph, and a line of its own for a language read from the other side', async()=>{
  caption('s1','The same','en'); caption('s2','words.','en'); caption('s3','אותן מילים!','he'); caption('s4','Yes.','en'); await typed();
  assert.deepEqual(wall(), [['en','ltr','The same words.'],['he','rtl','אותן מילים!'],['en','ltr','Yes.']]);
  caption('s3','אותן מילים, כן','he'); caption('s2','old words.','en'); await typed();      // set right where they are
  assert.deepEqual(wall(), [['en','ltr','The same old words.'],['he','rtl','אותן מילים, כן'],['en','ltr','Yes.']]);
  caption('s5','Da.','ro'); await typed();
  assert.deepEqual(wall().at(-1), ['en','ltr','Yes. Da.']);
});

const spaced=()=>[...rows().querySelectorAll('.w')].filter(w=>w.classList.contains('turn')).map(w=>w.textContent.trim());
test('two languages read from the same side share a line, a wider space between them', async()=>{
  caption('s1','One.','en'); caption('s2','Doi.','ro'); caption('s3','Trei.','ro'); caption('s4','Four.','en'); await typed();
  assert.deepEqual(wall(), [['en','ltr','One. Doi. Trei. Four.']]);
  assert.deepEqual(spaced(), ['One.','Trei.']);
  assert.deepEqual([...rows().querySelectorAll('.w')].map(w=>w.lang), ['en','ro','ro','en']);
  caption('s3','Trei, patru.','ro'); await typed();                          // the space moves on with the last word
  assert.deepEqual(spaced(), ['One.','patru.']);
});

test('or each on a line of its own, where the operator has it so', async()=>{
  const pace=own_line=>ev('wall.pace',{wps:8,lines:3,own_line});
  caption('s1','One.','en'); caption('s2','Doi.','ro'); await typed();
  pace(true); caption('s3','Trei.','ro'); caption('s4','Four.','en'); caption('s5','Cinci.','ro'); await typed();
  assert.deepEqual(wall().map(p=>p[2]), ['One. Doi. Trei.','Four.','Cinci.']);     // what was up stays as it was
  caption('s2','Doi, doi.','ro'); caption('s4','Four, four.','en'); await typed();
  assert.deepEqual(wall().map(p=>p[2]), ['One. Doi, doi. Trei.','Four, four.','Cinci.']);
  pace(false); caption('s6','Six.','en'); await typed();
  assert.deepEqual(wall().at(-1)[2], 'Cinci. Six.');
});

test('a caption that does not say its language goes on in the one before', async()=>{
  caption('s1','שלום','he'); caption('s2','לכם'); await typed();
  assert.deepEqual(wall(), [['he','rtl','שלום לכם']]);
});

test('set right after its first lines have scrolled off, a caption stays where it is', async()=>{
  caption('s1',say(20)+'.','en'); await typed();                             // lines of six: the first has gone
  assert.deepEqual(wall()[0][2].split(' ')[0], 'w7');
  const spans=[...rows().querySelectorAll('.w')], put=[];
  const {insertBefore,appendChild}=Elem.prototype;
  Elem.prototype.appendChild=function(n){ if(n.className==='w') put.push(n.textContent); return appendChild.call(this,n); };
  try{ caption('s1',say(20)+',','en'); await typed(); }finally{ Object.assign(Elem.prototype,{insertBefore,appendChild}); }
  assert.deepEqual(put, []);                                                 // nothing was put back, not for a moment
  assert.deepEqual([...rows().querySelectorAll('.w')], spans);
  assert.equal(wall()[0][2].split(' ').at(-1), 'w20,');
  caption('s1','new '+say(20)+',','en'); await typed();                      // one word more, before what is seen
  assert.equal(wall()[0][2].split(' ')[0], 'w7');
});

test('it shows what its own window has, and nothing of another', async()=>{
  const to=(cap,text,lang,on,final=true)=>ev('wall.caption',{cap,text,final,lang,on});
  to('s1','Dear friends,','en',['0','1']); to('s2','Queridos amigos,','es',['1']); to('s3','Дорогі друзі,','uk',[]); await typed();
  assert.deepEqual(wall(), [['en','ltr','Dear friends,']]);
  to('s4','Dragi prieteni.','ro',['0']); await typed();                      // the other one of the two that take turns
  assert.deepEqual(wall(), [['en','ltr','Dear friends, Dragi prieteni.']]);
  assert.equal(document.querySelectorAll('.win').length, 1);                 // one below the other in one paragraph, never two bands
});

test('a language that has left this projector takes its words along, from between the others', async()=>{
  const to=(cap,text,lang,on,final=true)=>ev('wall.caption',{cap,text,final,lang,on});
  to('s1','One.','en',['0']); to('s2','Doi.','ro',['0']); to('s3','Three.','en',['0']); await typed();
  to('s2','Doi.','ro',['1']); await typed();
  assert.deepEqual(wall(), [['en','ltr','One. Three.']]);
  to('s2','Doi, trei.','ro',['1']); to('s4','Four.','en',['0']); await typed();
  assert.deepEqual(wall().map(p=>p[2]).join(' '), 'One. Three. Four.');
});

test('it is told which window it is by the port that it was opened at', async()=>{
  assert.match(sock().url, /\/ws$/);
  sock().say({type:'snapshot',topic:'wall',seq:++seq,data:{epoch:1,rev:9,segs:[{id:'s7',text:'Buenas noches.',done:true,on:['1'],lang:'es'},{id:'s8',text:'Good night.',done:true,on:['0'],lang:'en'}],pace:{wps:8,lines:3}}});
  await typed();
  assert.equal(wall().at(-1)[2], 'Good night.');
});
