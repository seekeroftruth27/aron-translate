// Start and Stop, and the audio stream to the server (app/static/operator/listen.js): it tries
// until the server takes the stream, keeps the audio of the wait for the next socket, and a retry
// waiting its turn dies with Stop. The server is told when the page starts and stops listening.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick, settle} from './browser.js';
import {deviceSel, modelSel, paceEl, statusEl, streamDot, swapBtn, sxModelSel} from '../../app/static/operator/dom.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {J} from '../../app/static/operator/record.js';
import {issues} from '../../app/static/operator/health.js';
import * as L from '../../app/static/operator/languages.js';
import * as listen from '../../app/static/operator/listen.js';

const streams=()=>B.sockets.filter(s=>s.url.endsWith('/stt-stream'));
const last=()=>streams().at(-1);
const ws=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const said=t=>J.log.filter(e=>e.msg.includes(t)).length;
/** What a socket was told after its hello, its audio aside. */
const told=s=>s.sent.slice(1).filter(x=>typeof x==='string').map(x=>JSON.parse(x));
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

// The Pace rests where Soniox makes every caption: what is still cut there, the rows, is cut as
// Moderato cuts (2026-12-15: they followed a bar the operator could not see was in use).
test('the server is told the Pace the bar shows, and Moderato where the bar rests', async()=>{
  const was=[modelSel.value, paceEl.value], told=[];
  try{
    for(const model of [was[0],'none-fast']){
      modelSel.value=model; paceEl.value='3';
      listen.stop(); await listen.start(); await settle(); last().up();
      const {pace,min_chars}=JSON.parse(last().sent[0]).engine; told.push([pace,min_chars]);
    }
  }finally{ [modelSel.value,paceEl.value]=was; }
  assert.deepEqual(told, [[3,40],[2,25]]);
});

// A Swap made before Start was undone by it: the server starts at the first ticked (2026-12-15).
test('with Auto off the server is told which language is spoken; with it on it finds out', async()=>{
  const was=[L.langs.slice(), modelSel.value, caps.target_languages, caps.heard_languages], source=async()=>{
    listen.stop(); await listen.start(); await settle(); last().up();
    return JSON.parse(last().sent[0]).engine.source;
  };
  Object.assign(caps,{target_languages:['en','ro'], heard_languages:['en','ro']});
  try{
    L.setLangs(['en','ro']); L.savedAutoFlip(true);
    const auto=await source();
    listen.stop(); swapBtn.click();                                         // by hand: Auto goes off
    assert.deepEqual([auto, L.activeSrc, await source()], [undefined, 'ro', 'ro']);
    modelSel.value='none-fast'; assert.equal(await source(), undefined);     // Soniox's captions follow the speaker
  }finally{
    modelSel.value=was[1]; L.savedAutoFlip(true);
    Object.assign(caps,{target_languages:was[2], heard_languages:was[3]}); L.setLangs(was[0]);
  }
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

test('a socket the page closed is no error', async()=>{
  const old=last();
  listen.stop(); old.onerror&&old.onerror();
  assert.equal(said('Soniox stream socket error'), 0);
  await listen.start(); await settle(); last().onerror();                   // its own, lost
  assert.equal(said('Soniox stream socket error'), 1);
});

/** The audio a socket was sent after its hello: each frame's value, in tenths. */
const audio=s=>s.sent.slice(1).filter(x=>typeof x!=='string').map(b=>Math.round(new Int16Array(b)[0]/3276.7));
test('the audio of the wait goes first', ()=>{
  // The server has what it was sent; what was heard while the socket was down goes ahead
  // of the rest, across a second failure too.
  last().drop(); heard(0.1); tick(retryWait()); last().drop(); heard(-0.1); tick(retryWait()); last().up();
  heard(0.2);
  assert.deepEqual(audio(last()), [1,-1,2]);
  assert.ok(said('replayed 0.1 s from before the reopen'));
});

// Whatever is changed, the audio goes on: no setting closes the socket (2026-12-15: what was heard
// while the next one opened went nowhere, some 0.3 s of it each time).
test('a setting is told on the open socket, once a press; with none open, the next one opens with it', ()=>{
  const was=[modelSel.value, paceEl.value], n=streams().length, pick=m=>{ modelSel.value=m; modelSel.dispatchEvent(new Event('change')); };
  const other=[...modelSel.options].map(o=>o.value).find(v=>v!==was[0]&&v!=='none-fast');
  try{
    heard(0.1); pick(other); heard(0.2); tick(0); heard(0.3);
    assert.deepEqual([streams().length, audio(last()), told(last()).map(m=>[m.type,m.engine.model])], [n, [1,2,3], [['page',other]]]);
    last().drop(); pick(was[0]); tick(0); tick(retryWait());
    assert.equal(streams().length, n+1); last().up(); tick(0);
    assert.deepEqual([JSON.parse(last().sent[0]).engine.model, told(last())], [was[0], []]);
  }finally{ [modelSel.value,paceEl.value]=was; }
});

test('twenty seconds of it at most, the newest', ()=>{
  last().drop();
  const ms=1600/48;                                                         // a frame's length at 48 kHz
  for(let i=0;i<700;i++) heard(i<90?-0.1:0.1);                              // 23 s
  tick(retryWait()); last().up();
  const got=audio(last());
  assert.ok(Math.abs(got.length*ms-20000)<=2*ms && got.every(v=>v===1), got.length+' frames');
});

test('what is heard before Start, or after Stop, is no one\'s', async()=>{
  last().drop(); heard(0.1); listen.stop();
  await listen.start(); await settle(); heard(0.2); last().up(); heard(0.3);
  assert.deepEqual(audio(last()), [2,3]);
});

// Another recognizer is the server's to take up, and not another service: it used to Stop and Start.
test('another recognizer: told on the open socket, and the service goes on', ()=>{
  const n=streams().length, id=J.id, was=sxModelSel.value;
  const log=J.rows.length;
  sxModelSel.innerHTML='<option value="stt-rt-v5">v5</option><option value="stt-rt-v6">v6</option>'; sxModelSel.value='stt-rt-v6';
  try{
    sxModelSel.dispatchEvent(new Event('change')); heard(0.1); tick(0);
    assert.deepEqual([streams().length, listen.listening, J.id, J.rows.length, said('stopped')], [n, true, id, log, 0]);
    assert.deepEqual([told(last()).map(m=>[m.type,m.sx_model]), audio(last())], [[['page','stt-rt-v6']], [1]]);
  }finally{ sxModelSel.innerHTML=''; sxModelSel.value=was; }
});

// Another input, picked while listening, takes the old one's place and the service goes on.
test('another input takes the place of the old one', async()=>{
  const opened=[], n=streams().length, first=B.sources.at(-1);
  deviceSel.innerHTML='<option value="">Default</option><option value="usb">USB</option><option value="line">Line in</option>';
  const pick=v=>{ deviceSel.value=v; deviceSel.dispatchEvent(new Event('change')); };
  try{
    B.openMic=async c=>{ const s=new MediaStream(c.audio.deviceId&&c.audio.deviceId.exact||''); opened.push(s); return s; };
    pick('usb'); assert.equal(first.on, true);                              // the old one listens until the new one is open
    await settle();
    assert.deepEqual([opened.map(s=>s.id), first.on, first.stream.stopped, B.sources.at(-1).on, B.sources.at(-1).stream.id], [['usb'], false, true, true, 'usb']);
    assert.deepEqual([streams().length, listen.listening, said('stopped'), listen.micStream], [n, true, 0, opened[0]]);
    heard(0.1); assert.deepEqual(audio(last()), [1]);                       // on the same socket
    // two picks, and the first to be picked opens last: the newest stands
    const wait=[]; B.openMic=c=>new Promise(r=>wait.push(()=>{ const s=new MediaStream(c.audio.deviceId&&c.audio.deviceId.exact||''); opened.push(s); r(s); }));
    pick('line'); pick(''); wait[1](); await settle(); wait[0](); await settle();
    assert.deepEqual([listen.micStream.id, opened.map(s=>[s.id,s.stopped])], ['', [['usb',true],['',false],['line',true]]]);
    // one that does not open: the one before goes on, and the menu says so
    B.openMic=async()=>{ throw new Error('Requested device not found'); };
    pick('usb'); await settle();
    assert.deepEqual([deviceSel.value, listen.micStream.id, listen.micStream.stopped, listen.listening], ['', '', false, true]);
    assert.match(issues().find(i=>i.key==='mic').text, /could not be opened: Requested device not found/);
    // Stop while it opens: it is let go
    B.openMic=c=>new Promise(r=>wait.push(()=>{ const s=new MediaStream('late'); opened.push(s); r(s); }));
    pick('line'); listen.stop(); wait.at(-1)(); await settle();
    assert.deepEqual([opened.at(-1).id, opened.at(-1).stopped, listen.micStream], ['late', true, null]);
  }finally{ B.openMic=null; deviceSel.innerHTML='<option value="">Default device</option>'; }
});

test('an input the browser will not join to the graph: from the start, with it', async()=>{
  const ctx=B.contexts.at(-1), make=ctx.createMediaStreamSource;
  deviceSel.innerHTML='<option value="">Default</option><option value="usb">USB</option>';
  B.devices=[{kind:'audioinput', deviceId:'usb', label:'USB'}];
  B.openMic=async c=>new MediaStream(c.audio.deviceId&&c.audio.deviceId.exact||'');
  ctx.createMediaStreamSource=()=>{ throw new Error('different sample-rate'); };
  try{
    deviceSel.value='usb'; deviceSel.dispatchEvent(new Event('change')); await settle();
    assert.deepEqual([listen.listening, listen.micStream.id, B.contexts.at(-1)===ctx], [true, 'usb', false]);
  }finally{ ctx.createMediaStreamSource=make; B.openMic=B.devices=null; deviceSel.innerHTML='<option value="">Default device</option>'; }
});

// The menu's choice is known only once the browser lists the inputs, which a first Start waits for:
// the service is opened on the default one, and moves to it.
test('the input chosen, listed only after Start, is the one that listens', async()=>{
  listen.stop();
  deviceSel.innerHTML='<option value="">Default device</option>'; deviceSel.dataset.want='usb';
  B.devices=[{kind:'audioinput', deviceId:'usb', label:'USB'}];
  B.openMic=async c=>new MediaStream(c.audio.deviceId&&c.audio.deviceId.exact||'');
  try{
    await listen.start(); await settle();
    assert.deepEqual([deviceSel.value, listen.micStream.id, listen.listening], ['usb', 'usb', true]);
  }finally{ B.openMic=B.devices=null; delete deviceSel.dataset.want; deviceSel.innerHTML='<option value="">Default device</option>'; }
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
