// A MediaSource that runs dry halts 0.1-0.15 s short of its last sample and plays the rest only
// after the next append, glued to the next clip ("hear... ts", 2026-11-22). So a finished clip
// with nothing behind it gets silence after it, just before the voice would run out, and nothing
// else does (app/static/operator/player.js: enqueueAudio, armPad, mp3Frame, mp3Silence).
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, FakeAudio} from './browser.js';
import {caps} from '../../app/static/operator/caps.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX, ELEVEN} from './helpers.js';

let target=0;                     // seconds of speech queued ahead, whatever the clips add
const qBytes=()=>P.AU.q.reduce((n,x)=>n+x.buf.length,0);
function audio(){
  const a=new FakeAudio();
  a.buffered={get length(){ return 1; }, start:()=>0, end:()=>target-qBytes()/16000};
  return a;
}
beforeEach(()=>{
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  if(P.AU.padTimer){ clearTimeout(P.AU.padTimer); P.AU.padTimer=0; }
  P.resetAudioTickets();                         // which opens the voice's element, as Start does
  P.AU.el.buffered=audio().buffered;
  caps.el_voice_mode='clauses'; target=0;
});
const set=({queued, clauses})=>{ if(queued!=null) target=queued; if(clauses!=null) caps.el_voice_mode=clauses?'clauses':''; };
const feed=(last=false, bytes=mp3(SONIOX))=>{ if(!P.AU.el) P.AU.el=audio(); P.enqueueAudio(b64(bytes), last, null); };
const padWait=()=>{ const t=B.timers.find(t=>t.id===P.AU.padTimer); return t?Math.round(t.at-B.t):null; };
function fire(){ const t=B.timers.find(t=>t.id===P.AU.padTimer); B.timers=B.timers.filter(x=>x!==t); t.fn(); }
const q=()=>P.AU.q.map(x=>({n:x.buf.length, el:x.el, head:[...x.buf.slice(0,4)]}));

test('the frame shape of Soniox and ElevenLabs', ()=>{
  const sx=P.mp3Frame(Uint8Array.from(mp3(SONIOX)));
  assert.deepEqual([[...sx.header], sx.s, sx.bytes], [[0xFF,0xF3,0xC4,0xC4], 0.024, 384]);
  const el=P.mp3Frame(Uint8Array.from(mp3(ELEVEN,3,false)));
  assert.deepEqual([...el.header], [0xFF,0xFB,0x90,0x64]);         // no CRC, no padding
  assert.equal(el.bytes, 417);
});

test('silence goes on just before the voice runs out', ()=>{
  set({queued:3});
  feed(); feed(true);
  assert.equal(q().length, 2);                                     // not yet: 3 s still to play
  assert.equal(padWait(), 2600);
  set({queued:0.4}); fire();
  const got=q();
  assert.equal(got.length, 3);
  assert.deepEqual(got[2].head, [0xFF,0xF3,0xC4,0xC4]);
  assert.equal(got[2].n, 384*13);                                  // at least 0.3 s, in 24 ms frames
  assert.equal(got[2].el, null);                                   // no line of its own
});

test('not when the next clip comes in time', ()=>{
  set({queued:3}); feed(true);
  set({queued:5}); feed();                                         // the next clip's first slice
  assert.equal(padWait(), null);
  feed(true);
  set({queued:0.2}); fire();
  assert.equal(q().length, 4);                                     // one pad, after the second clip only
});

test('not in the middle of a clip', ()=>{
  set({queued:0.1}); feed();                                       // still streaming: the voice runs dry mid-word
  assert.equal(q().length, 1);
  assert.equal(padWait(), null);
});

test('at once when it is already running out', ()=>{
  set({queued:0.2}); feed();
  assert.equal(q().length, 1);
  feed(true, []);                                                  // a clip may close with an empty slice
  assert.equal(q().length, 2);
});

test('the wait follows the pace', ()=>{
  P.schedulePace(1.25);                                            // before the voice exists: from now
  set({queued:4.4}); feed(true);
  assert.equal(padWait(), 3200);
});

test('not for the continuous stream', ()=>{
  set({queued:0.2, clauses:false}); feed(true);
  assert.equal(q().length, 1);
});
