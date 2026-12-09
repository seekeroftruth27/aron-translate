// Start and Stop, and the audio stream to the server (app/static/operator/listen.js): it tries
// until the server takes the stream, keeps the audio of the wait for the next socket, and a retry
// waiting its turn dies with Stop. The server is told when the page starts and stops listening.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick, settle} from './browser.js';
import {statusEl, streamDot} from '../../app/static/operator/dom.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {J} from '../../app/static/operator/record.js';
import * as listen from '../../app/static/operator/listen.js';

const streams=()=>B.sockets.filter(s=>s.url.endsWith('/stt-stream'));
const last=()=>streams().at(-1);
const ws=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const said=t=>J.log.filter(e=>e.msg.includes(t)).length;
/** The wait the stream's retry was given, as it was set. */
const retryWait=()=>{ const t=B.timers.filter(t=>t.every==null).sort((a,b)=>b.id-a.id)[0]; return t?Math.round(t.at-B.t):null; };
/** What the microphone hears while the socket is down: a frame of one value. */
const heard=v=>B.nodes.at(-1).port.onmessage({data:new Float32Array(1600).fill(v)});

before(()=>{ caps.stt_stream=true; });
beforeEach(async()=>{
  if(listen.listening) listen.stop();
  J.log.length=0; statusEl.textContent='';
  await listen.start(); await settle();
  last().up(); last().say({engine:true});
});

test('the server takes the stream', ()=>{
  assert.equal(JSON.parse(last().sent[0]).engine.constructor, Object);      // the hello says it is the engine's
  assert.deepEqual([streamDot.className, statusEl.textContent], ['dot live', '']);
});

test('it never gives up, and slows to every five seconds', ()=>{
  const waits=[];
  last().drop();
  for(let i=0;i<40;i++){ const w=retryWait(); waits.push(w); tick(w); last().drop(); }
  assert.deepEqual(waits.slice(0,5), [1000,2000,4000,5000,5000]);
  assert.deepEqual([...new Set(waits.slice(4))], [5000]);
  assert.ok(said('reconnecting')<10);
});

test('back', ()=>{
  last().drop(); tick(retryWait()); last().up();
  assert.equal(streamDot.className, 'dot reconnecting');                    // open, but not taken yet
  last().say({engine:true});
  assert.equal(statusEl.textContent, '');
  last().drop();
  assert.equal(retryWait(), 1000);                                          // the count starts again
});

test('the server says why', ()=>{
  last().drop(); tick(retryWait()); last().up(); last().say({error:'Soniox key not configured'}); last().drop();
  assert.match(streamDot.title, /Soniox key not configured/);
  assert.match(statusEl.textContent, /Soniox key not configured/);
});

test('only the first message is read', ()=>{
  last().say({error:'later'});
  assert.deepEqual([statusEl.textContent, streamDot.className], ['', 'dot live']);
});

test('one stream after Stop and Start during a retry', async()=>{
  const n=streams().length;
  last().drop(); listen.stop(); await listen.start(); await settle();
  assert.equal(streams().length, n+1);
  tick(6000);
  assert.equal(streams().length, n+1);                                      // the retry died with Stop
});

test('Stop during a retry opens nothing', ()=>{
  const n=streams().length;
  last().drop(); listen.stop(); tick(6000);
  assert.equal(streams().length, n);
});

test('a socket the page closed is no error', ()=>{
  const old=last();
  listen.restartSonioxSocket('a setting');
  old.onerror&&old.onerror();
  assert.equal(said('Soniox stream socket error'), 0);
  last().onerror();                                                         // its own, lost
  assert.equal(said('Soniox stream socket error'), 1);
});

test('the audio of the wait goes first', ()=>{
  // The server has what it was sent; what was heard while the socket was down goes ahead
  // of the rest, across a second failure too.
  last().drop(); heard(0.1); tick(retryWait()); last().drop(); heard(-0.1); tick(retryWait()); last().up();
  const audio=last().sent.slice(1).map(b=>Math.sign(new Int16Array(b)[0]));
  assert.deepEqual(audio, [1,-1]);
  assert.ok(said('replayed 0.1 s from before the reopen'));
});

test('the server is told when the page starts listening, and stops', async()=>{
  listen.stop();
  chan.open(); ws().up(); ws().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
  const cmds=()=>ws().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd').map(m=>m.name);
  await listen.start(); await settle();
  assert.ok(cmds().includes('listen.start'));
  listen.stop();
  assert.ok(cmds().includes('listen.stop'));
});

test('another page takes the stream: this one stands down, and does not take it back', ()=>{
  const n=streams().length;
  last().say({taken:'another page'});
  assert.equal(listen.listening, false);
  assert.equal(statusEl.textContent, 'Another Áron window took over the service.');
  tick(30000);
  assert.equal(streams().length, n);                                       // no reconnect: it is the other's now
  assert.equal(last().sent.map(x=>typeof x==='string'?JSON.parse(x):null).filter(m=>m&&m.type==='stop').length, 0);
  assert.equal(said('another Áron window took over'), 1);
});

test('Start asks first when another page is listening', async()=>{
  listen.stop();
  if(!chan.ws) chan.open();
  const w=B.sockets.filter(s=>s.url.endsWith('/ws')).at(-1);
  w.up(); w.say({type:'welcome', protocol:1, epoch:'e9', seq:0, role:'operator'});
  w.say({type:'transcript.state', seq:9001, at:1, data:{listening:true, session:J.id, client:'another page', audio:true}});
  const was=globalThis.confirm;
  let asked='';
  globalThis.confirm=q=>{ asked=q; return false; };
  try{
    await listen.userStart(); await settle();
    assert.match(asked, /already listening in another window/);
    assert.equal(listen.listening, false);
    globalThis.confirm=()=>true;
    await listen.userStart(); await settle();
    assert.equal(listen.listening, true);
  }finally{ globalThis.confirm=was; }
});
