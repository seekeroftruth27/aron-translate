// A page for one language alone: /projector?lang=es, for OBS or a screen in a room of its own, shows Spanish
// wherever the table has it, and as it is said while it is the one being spoken (app/static/projector/main.js).
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {B, ROOT, loadMarkup, settle, tick} from './browser.js';

let seq=0;
const sock=()=>B.sockets.at(-1), ev=(type,data)=>sock().say({type,seq:++seq,at:1,data});
const caption=(cap,text,lang,on)=>ev('wall.caption',{cap,text,final:true,lang,on});
const typed=async()=>{ for(let i=0;i<60;i++){ tick(250); if(i%8===0) sock().say({type:'ping'}); } await settle(); };
const shown=()=>document.querySelectorAll('.w').filter(w=>!w.classList.contains('exit')).map(w=>w.textContent.trim()).join(' ');

before(async()=>{
  globalThis.BroadcastChannel=undefined;
  globalThis.matchMedia=q=>({matches:/reduced-motion/.test(q)});
  B.answer=url=>url.startsWith('/caps')?{projector_socket:true,projector_lines:3,projector_screen:'1'}:undefined;
  loadMarkup(path.join(ROOT,'app','projector.html'));
  location.search='?lang=ES';                                // in capitals
  await import('../../app/static/projector/main.js');
  await settle(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'view'});
  sock().say({type:'snapshot',topic:'wall',seq:++seq,data:{epoch:1,rev:1,segs:[{id:'s0',text:'Hola.',done:true,on:['0'],lang:'es'},{id:'s9',text:'Hello.',done:true,on:['1'],lang:'en'}],pace:{wps:8,dwell:0,lines:3}}});
});

test('it says which language it shows, and shows that one wherever it is', async()=>{
  assert.match(sock().url, /\/ws\?lang=es$/);
  caption('s1','Good morning.','en',['0','1']); caption('s2','Buenos días.','es',[]); await typed();
  assert.equal(shown(), 'Hola. Buenos días.');
  caption('r5-1','Gracias, hermano.','es',[]); caption('s4','Thank you, brother.','en',['1']); await typed();        // as it was said
  assert.equal(shown(), 'Hola. Buenos días. Gracias, hermano.');
});
