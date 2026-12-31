// What the server's detectors hear in this page's microphone (app/static/operator/sound.js): the
// status part "sound", in the tip of the input under the buttons and in the diagnostics.
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {issues} from '../../app/static/operator/health.js';
import * as listen from '../../app/static/operator/listen.js';
import '../../app/static/operator/status.js';

const $=id=>document.getElementById(id);
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const say=(seq,data)=>sock().say({type:'status.sound', seq, at:0, data});

before(()=>{ chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'}); });

test("the input's tip says whether the music detector is ready", ()=>{
  say(1, {music:'ready', heard:{}, ms:22});
  assert.equal($('inputTip').title, 'Default device\nMusic detector: ready');
  say(2, {music:'error', heard:{}, ms:null});
  assert.match($('inputTip').title, /Music detector: unavailable/);
});

test('the diagnostics show what was heard last', ()=>{
  $('debug').click();
  say(4, {music:'ready', heard:{}, ms:22});
  assert.match($('diagMusic').textContent, /waiting for audio/);
  say(5, {music:'ready', heard:{music:{music:0.9,speech:0.1,drums:0.2}, prayer:{depth:1.1,harm:0.7,db:-20,voices:0.98}}, ms:22});
  assert.match($('diagMusic').textContent, /music {2}90% {2}speech {2}10% {2}drums {2}20% {2}this window {2}90% {3}22 ms a run/);
  assert.match($('diagPrayer').textContent, /depth 1\.10 {2}pitch 0\.70 {2}voices {2}98%/);
  say(6, {music:'ready', heard:{music:{music:0.01,speech:0.02,drums:0}, prayer:{depth:null,harm:null,db:-90,voices:null}}, ms:22});
  assert.match($('diagMusic').textContent, /too quiet to judge/);
  assert.match($('diagPrayer').textContent, /voices {2}— {3}\(no sound\)/);
});

test('a Gate whose detector is silent is on the health light: it cannot move the Mic', async()=>{
  let seq=100;
  const mic=(deaf,more={})=>sock().say({type:'mic.changed', seq:++seq, at:0, data:{mode:'speaking',by:'operator',manual:false,page:chan.client,
                                        gates:{music:true,prayer:false},hears:null,held_back:false,nudge:false,deaf,did:[],...more}});
  const says=()=>issues().filter(i=>i.key==='gate').map(i=>[i.level,i.text]);
  caps.stt_stream=true; await listen.start(); await settle();
  mic([]); assert.deepEqual(says(), []);
  mic(['music']); assert.deepEqual(says(), [['warn','Gate music hears nothing']]);
  mic(['music','prayer']); assert.deepEqual(says(), [], 'no sound at all: the server says that itself');
  mic(['music'],{gates:{music:false,prayer:false}}); assert.deepEqual(says(), [], 'the Gate is off');
  mic(['music']); assert.equal(says().length, 1);
  listen.stop(); mic([],{page:null}); assert.deepEqual(says(), []);
});
