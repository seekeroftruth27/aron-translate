// This computer's microphones and outputs (app/static/shared/devices.js), on the operator page. What
// is picked stays picked while it is not plugged in: the menu and the light say so, nothing else takes
// its place, and it is taken up again once it is back. Only "Default" follows the computer. The outputs
// are the table's in Settings › Voice (places.test.js), each with a voice of its own.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, device, plugged, settle, tick} from './browser.js';
import {deviceSel, ttsBox} from '../../app/static/operator/dom.js';
import {caps} from '../../app/static/operator/caps.js';
import {mics} from '../../app/static/operator/devices.js';
import {issues} from '../../app/static/operator/health.js';
import {AU, playerOf} from '../../app/static/operator/player.js';
import {loadSettings, plan, takeSettings} from '../../app/static/operator/settings.js';
import * as listen from '../../app/static/operator/listen.js';

const BUILT=device('input','built-in','Built-in'), USB=device('input','usb','Microphone (USB Audio)'),
      SPEAKERS=device('output','speakers','Speakers'), HALL=device('output','hall','Hall');
const ALL=[BUILT,USB,SPEAKERS,HALL], without=(...gone)=>ALL.filter(d=>!gone.includes(d));
const pick=async(sel,id)=>{ sel.value=id; sel.dispatchEvent(new Event('change')); await settle(); };
const issue=key=>issues().find(i=>i.key===key), menu=sel=>[...sel.options].map(o=>o.textContent);
const pass=async ms=>{ for(;ms>0;ms-=500){ tick(Math.min(ms,500)); await settle(); } };
const line=()=>document.getElementById('status').textContent;
/** The table: which language is spoken on which output. */
const speakers=t=>takeSettings({values:{speakers:t},plan:{...plan,voice:{languages:['en','es']},room:{screens:{},speakers:t}}});
const mic=()=>[listen.micStream.id, listen.micStream.stopped, listen.listening];

before(()=>{ caps.stt_stream=true; });
beforeEach(async()=>{
  if(listen.listening) listen.stop();
  mics.pick={id:'',name:''}; ttsBox.checked=false; speakers({en:''});
  if(test.names) await plugged(ALL);
  await pass(500);
});

test('before the browser tells the names, nothing is said to be missing', async()=>{
  mics.pick={id:'usb',name:USB.label};
  await plugged([device('input','',''),device('output','','')]);
  assert.deepEqual([menu(deviceSel), deviceSel.value, issue('mic.away')], [['Default device','Input 1'], '', undefined]);
  test.names=true;                                        // and from here on it does
});

test('the menu has what there is, and this browser keeps what is picked, with its name', async()=>{
  assert.deepEqual(menu(deviceSel), ['Default device',BUILT.label,USB.label]);
  await pick(deviceSel,'usb');
  const kept=JSON.parse(localStorage.getItem('ct_audio'));
  assert.deepEqual([kept.device,kept.deviceName], ['usb',USB.label]);
  mics.pick={id:'',name:''}; loadSettings();
  assert.deepEqual(mics.pick, {id:'usb',name:USB.label});
});

test('one picked and not plugged in stays in the menu, and the light says so until it is', async()=>{
  await pick(deviceSel,'usb'); await plugged(without(USB));
  assert.deepEqual([deviceSel.value, menu(deviceSel).at(-1), mics.away], ['usb','Not plugged in: '+USB.label,USB.label]);
  assert.deepEqual([issue('mic.away').level, issue('mic.away').text], ['error','The microphone is not plugged in: '+USB.label]);
  await plugged(ALL);
  assert.deepEqual([deviceSel.value, menu(deviceSel).length, mics.away, issue('mic.away')], ['usb',3,'',undefined]);
});

test('known by its name where its id is a new one: at another port, Windows numbers it', async()=>{
  await pick(deviceSel,'usb');
  await plugged([BUILT,device('input','usb-2','Microphone (2- USB Audio)')]);
  assert.deepEqual([deviceSel.value, mics.pick, issue('mic.away')], ['usb-2',{id:'usb-2',name:'Microphone (2- USB Audio)'},undefined]);
});

const TWIN=device('input','twin','Microphone (2- USB Audio)'), MOVED=device('input','usb-3','Microphone (3- USB Audio)');
test('another of the same make, there all the while, never takes its place', async()=>{
  await plugged([...ALL,TWIN]); await pick(deviceSel,'usb'); await listen.start(); await settle();
  const waits=()=>assert.deepEqual([...mic(), mics.pick.id, issue('mic.away').level], ['usb',true,true,'usb','error']);
  await plugged([BUILT,TWIN]); await pass(3000); waits();
  await plugged([]); await plugged([BUILT,TWIN]); await pass(3000); waits();      // the hub of both, off and on: the other is back first
  await plugged([BUILT,TWIN,MOVED]);                      // back, at another port
  assert.deepEqual([...mic(), mics.pick.id, issue('mic.away')], ['usb-3',false,true,'usb-3',undefined]);
});

test('a page that opens and does not find it: one of its make is it, at another port, unless there were two', async()=>{
  const opens=async(kept,...there)=>{ mics.others=null; mics.pick={id:'old',name:USB.label,...kept}; await plugged(there); return mics.pick.id; };
  assert.equal(await opens({},BUILT,TWIN), 'twin');
  assert.equal(await opens({alike:true},BUILT,TWIN), 'old');
  await plugged([BUILT,TWIN,MOVED]); assert.equal(mics.pick.id, 'usb-3');          // plugged in since
  for(const kept of [{},{alike:true}]) assert.equal(await opens(kept,BUILT,TWIN,USB), 'usb');       // its very name: only its id is another
  loadSettings(); assert.deepEqual(mics.pick, {id:'usb',name:USB.label,alike:true});               // that there are two is kept
});

test('a start with nobody there, and a browser that names no device before it may use one', async()=>{
  await pick(deviceSel,'usb'); await plugged(without(USB)); listen.startAlone(listen.start); await settle();
  const {enumerateDevices}=navigator.mediaDevices; B.devices=ALL;
  navigator.mediaDevices.enumerateDevices=async()=>[device('input','','')];
  try{ await pass(2000); assert.equal(listen.listening, true); }finally{ navigator.mediaDevices.enumerateDevices=enumerateDevices; }
});

test('one that an earlier version kept has no name: the default, as it was then', async()=>{
  mics.pick={id:'gone',name:''}; await plugged(ALL);
  assert.deepEqual([deviceSel.value, issue('mic.away')], ['',undefined]);
});

test('the microphone picked is unplugged in the middle of a service, and goes on by itself when it is back', async()=>{
  await pick(deviceSel,'usb'); await listen.start(); await settle();
  assert.deepEqual(mic(), ['usb',false,true]);
  await plugged(without(USB));
  await pass(9000);
  assert.deepEqual([...mic(), issue('mic'), issue('mic.away').level], ['usb',true,true,undefined,'error']);   // no other takes its place
  await plugged(ALL);
  assert.deepEqual([...mic(), issue('mic.away')], ['usb',false,true,undefined]);
  assert.equal(B.sources.at(-1).on, true);
});

test('back before the browser says that the devices changed: it is tried again every two seconds', async()=>{
  await pick(deviceSel,'usb'); await listen.start(); await settle();
  await plugged(without(USB)); B.devices=ALL; await pass(2000);
  assert.deepEqual(mic(), ['usb',false,true]);
});

test('the default one is unplugged: the service goes on with the one there is now, and says which', async()=>{
  await listen.start(); await settle();
  assert.deepEqual(mic(), ['built-in',false,true]);
  await plugged(without(BUILT));
  assert.deepEqual([...mic(), deviceSel.value], ['usb',false,true,'']);
  assert.deepEqual([issue('mic').level, issue('mic').text], ['warn','The microphone was unplugged, and Áron listens to '+USB.label+' now']);
  await plugged([SPEAKERS]);                              // and none is left
  assert.deepEqual([...mic(), issue('mic').level, issue('mic').text], ['usb',true,true,'error','The microphone was unplugged']);
  await plugged(without(BUILT));
  assert.deepEqual([...mic(), issue('mic')], ['usb',false,true,undefined]);
});

test('so does the browser’s own entry for the default one', async()=>{
  const now=l=>device('input','default','Default - '+l);
  await plugged([now('Built-in'),BUILT,USB]); await pick(deviceSel,'default'); await listen.start(); await settle();
  await plugged([USB]); assert.deepEqual([listen.micStream.stopped, issue('mic').level], [true,'error']);
  await plugged([now(USB.label),USB]);
  assert.deepEqual([...mic(), mics.pick.name], ['default',false,true,'Default - '+USB.label]);
  assert.match(issue('mic').text, /Áron listens to Default - Microphone \(USB Audio\) now/);
});

test('Start with the one picked not there: it says so, once', async()=>{
  await pick(deviceSel,'usb'); await plugged(without(USB));
  await listen.start(); await settle();
  assert.deepEqual([listen.listening, issue('mic'), issue('mic.away').level], [false,undefined,'error']);
  assert.match(line(), /^The microphone is not plugged in\. Plug it in, .* press Start again\.$/);
  await plugged(ALL); await listen.start();
  assert.deepEqual([listen.listening, line()], [true,'']);
});

test('a start with nobody there waits for the microphone: its mixer is not on yet', async()=>{
  await pick(deviceSel,'usb'); await plugged(without(USB));
  listen.startAlone(listen.start); await settle();
  const waits=()=>{ assert.equal(listen.listening, false); assert.match(line(), /starts by itself once it is\.$/); };
  waits(); await pass(60000); waits();
  await plugged([BUILT,MOVED]); await pass(2000);         // at another port, too
  assert.deepEqual([...mic(), line()], ['usb-3',false,true,'']);
  listen.stop(); await pass(4000); assert.equal(listen.listening, false);               // and Stop is Stop
});

test('and for any at all, where none is picked; but not for ever', async()=>{
  await plugged([SPEAKERS]); listen.startAlone(listen.start); await settle(); await pass(4000);
  assert.equal(listen.listening, false);
  await plugged(without(BUILT)); await pass(2000);
  assert.deepEqual(mic(), ['usb',false,true]);
  listen.stop(); await plugged([SPEAKERS]); listen.startAlone(listen.start); await settle();
  tick(2*3600000); await settle();
  assert.match(line(), /press Start again/);              // given up: whoever plugs one in now may mean something else
  await plugged(ALL); await pass(4000); assert.equal(listen.listening, false);
});

test('each output has a voice of its own: one is unplugged and silent, not in the room, and the other goes on', async()=>{
  speakers({en:'Hall',es:''}); ttsBox.checked=true; await listen.start(); await settle();
  const {AU:hall}=playerOf('Hall');
  assert.deepEqual([hall.el.sinkId,hall.el.muted,AU.el.sinkId,AU.el.muted], ['hall',false,'',false]);
  assert.notEqual(hall.el, AU.el);
  const {setSinkId}=hall.el, moved=[];
  hall.el.setSinkId=function(id){ moved.push([id,this.muted]); return setSinkId.call(this,id); };
  await plugged(without(HALL)); await pass(500);
  assert.deepEqual(moved, [['',true]]);                   // muted first: not a word of it is in the room
  assert.deepEqual([hall.el.sinkId,hall.el.muted,AU.el.muted], ['',true,false]);
  assert.deepEqual([issue('voice.out.Hall').level, issue('voice.out.Hall').text, issue('voice.out')], ['error','en is not heard: its output is not plugged in: Hall',undefined]);
  ttsBox.checked=false; await pass(500); assert.equal(issue('voice.out.Hall'), undefined);         // no voice, nothing to say of it
  ttsBox.checked=true; await plugged(ALL); await pass(500);
  assert.deepEqual([hall.el.sinkId,hall.el.muted,issue('voice.out.Hall')], ['hall',false,undefined]);
  hall.el.setSinkId=setSinkId;
});

test('an output picked in the middle of a service has its voice from then on, and one given up falls silent', async()=>{
  ttsBox.checked=true; await listen.start(); await settle();
  const n=B.audio.length; speakers({en:'',es:'Speakers'}); await settle();
  assert.equal(B.audio.length, n+1);                      // opened as it is picked: that window is in front
  const {AU:own}=playerOf('Speakers'); assert.equal(own.el.sinkId, 'speakers');
  own.q.push({buf:new Uint8Array(4),el:null}); speakers({en:''});
  assert.equal(own.q.length, 0);
});

test('an output that is there and does not open: silent, until it does', async()=>{
  speakers({en:'Hall'}); ttsBox.checked=true; await listen.start(); await settle();
  const {AU:hall}=playerOf('Hall'), {setSinkId}=hall.el; hall.el.sinkId='';
  hall.el.setSinkId=async()=>{ throw new Error('busy'); };
  await plugged(ALL); await pass(500);
  assert.deepEqual([hall.el.muted, issue('voice.out.Hall').text], [true,'The voice is silent: its output cannot be reached: busy']);
  hall.el.setSinkId=setSinkId; await plugged(ALL); await pass(500);
  assert.deepEqual([hall.el.sinkId,hall.el.muted,issue('voice.out.Hall')], ['hall',false,undefined]);
});
