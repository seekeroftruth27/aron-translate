// How words come up on the wall (app/projector.html, app/static/projector/main.js): on an even slope that follows the
// pace, from the side a language is read from, and with no wait where a line is full.
// The stand-in browser lays nothing out, so a line here is six words.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {B, Elem, ROOT, loadMarkup, settle, tick} from './browser.js';

const LINE=30, WIDE=6, rows=()=>document.getElementById('capRows');
const lines=()=>{ const at=new Map(); let n=0;
  for(const p of rows().children){ p.children.forEach((w,i)=>at.set(w,n+Math.floor(i/WIDE))); n+=Math.ceil(p.children.length/WIDE); }
  return {at,n}; };
// Each word as its entrance starts: the page asks where it is once it is dark, before it lets it go.
const starts=[], first=new Map();
Object.defineProperties(Elem.prototype,{
  offsetTop:{configurable:true,get(){ return (lines().at.get(this)||0)*LINE; }},
  offsetHeight:{configurable:true,get(){ return this===rows()?lines().n*LINE:0; }},
  getBoundingClientRect:{configurable:true,value(){
    if(this.classList.contains('w')) starts.push({w:this.textContent.trim(), up:this.classList.contains('up'), n:this.style['--n'], ms:this.style['--up'], from:this.style.maskPosition, dark:this.style.opacity});
    return {x:0,y:0,left:0,top:0,right:0,bottom:0,width:0,height:0}; }},
});
let seq=0;
const sock=()=>B.sockets.at(-1), ev=(type,data)=>sock().say({type,seq:++seq,at:1,data});
const caption=(cap,text,lang='en')=>ev('wall.caption',{cap,text,final:true,lang});
const pace=wps=>ev('wall.pace',{wps,lines:3});
const words=()=>rows().querySelectorAll('.w').filter(w=>!w.classList.contains('exit')).map(w=>w.textContent.trim());
/** Time passes in small steps; when each word came up is noted, in ms from the start. */
function run(ms){ for(let t=0;t<ms;t+=10){ tick(10); if(B.t%2000<10) sock().say({type:'ping'}); for(const w of words()) if(!first.has(w)) first.set(w,B.t-began); } }
let began=0;
const say=(n,from=1)=>Array.from({length:n},(_,i)=>'w'+(i+from)).join(' ');

before(async()=>{
  globalThis.BroadcastChannel=undefined;
  globalThis.matchMedia=()=>({matches:false});
  B.answer=url=>url.startsWith('/caps')?{projector_socket:true,projector_lines:3}:undefined;
  loadMarkup(path.join(ROOT,'app','projector.html'));
  await import('../../app/static/projector/main.js');
  await settle(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'view'});
  sock().say({type:'snapshot',topic:'wall',seq:++seq,data:{epoch:1,rev:1,segs:[],pace:{wps:8,lines:3}}});
});
beforeEach(()=>{ ev('wall.clear',{epoch:seq}); starts.length=0; first.clear(); began=B.t; });

test('the slope is half the pace in words, rounded up, so a letter takes half a second at any pace', ()=>{
  for(const [wps,n,ms] of [[8,4,'625ms'],[19,10,'579ms'],[3,2,'1000ms'],[9,5,'667ms'],[2,1,'1000ms']]){
    ev('wall.clear',{epoch:seq}); starts.length=0; pace(wps); caption('s'+seq,'One two three.'); run(3000);
    assert.deepEqual(starts.map(s=>[s.w,s.up,s.n,s.ms]), [['One',true,n,ms],['two',true,n,ms],['three.',true,n,ms]], wps+' a second');
  }
  assert.deepEqual(rows().querySelectorAll('.up'), []);                       // and then they are plain text again
});

test('more waiting than it can type at that pace: it hurries, and the slope with it', ()=>{
  pace(8); caption('s1',say(30)); run(300);
  assert.ok(starts[0].n>4, 'the slope of the first word: '+starts[0].n);
});

test('a word is lit from the side its language is read from', ()=>{
  pace(8); caption('s1','One'); caption('s2','אותן','he'); run(1500);
  assert.deepEqual(starts.map(s=>[s.w,s.from]), [['One','100% 0'],['אותן','0 0']]);
});

test('the whole sentence at once fades in as it stands, and so does what a correction puts among other words', ()=>{
  pace(0); caption('s1','One two three.'); run(100);
  assert.deepEqual(starts.map(s=>[s.w,s.up,s.dark]), [['One',false,'0'],['two',false,'0'],['three.',false,'0']]);
  pace(8); ev('wall.clear',{epoch:seq}); caption('s2','One two three.'); run(2500); starts.length=0;
  caption('s2','One two new three.'); run(100);
  assert.deepEqual(starts.map(s=>[s.w,s.up,s.dark]), [['new',false,'0']]);
});

test('it types on over the end of a line, and an older version that asks for a wait there gets none', ()=>{
  for(const p of [{wps:8,lines:3},{wps:8,lines:3,dwell:1000}]){
    ev('wall.clear',{epoch:seq}); first.clear(); ev('wall.pace',p); caption('s'+seq,say(8)); run(3000);
    assert.ok(Math.abs(first.get('w7')-first.get('w6')-125)<40, String(first.get('w7')-first.get('w6')));
  }
});
