// The one element the voice plays in (app/static/shared/player.js, initAudioOut). It is opened at
// Start, in front of the operator: a browser opens no media in a window that is behind another, and
// a voice whose first sentence came there was never heard. A pause that nobody here asked for (a media
// key, a headset's button) does not end the voice.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick, settle} from './browser.js';
import {J} from '../../app/static/operator/record.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX} from './helpers.js';

beforeEach(()=>{
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  document.hidden=false; J.log.length=0;
  P.resetAudioTickets();
});
const logged=t=>J.log.filter(e=>e.msg.includes(t)).length;
/** Its media opens, with `s` seconds in it. */
const opens=s=>{ P.AU.ms.readyState='open'; for(const l of P.AU.ms._on.sourceopen||[]) l.fn();
                 P.AU.el.buffered={get length(){ return s?1:0; }, start:()=>0, end:()=>s}; };

test('opened at Start, before there is anything to say, and once', async()=>{
  const el=P.AU.el, n=B.audio.length;
  assert.match(el.src, /^blob:/);
  P.resetAudioTickets(); P.enqueueAudio(b64(mp3(SONIOX)),true,null);
  assert.equal(P.AU.el, el); assert.equal(B.audio.length, n);
  opens(0); assert.equal(P.AU.sb.appended.length, 1);
});

test('paused from outside this page, it goes on', async()=>{
  opens(5); P.enqueueAudio(b64(mp3(SONIOX)),true,null);
  assert.deepEqual([P.AU.started, P.AU.el.paused], [true,false]);
  P.AU.el.pause();
  assert.deepEqual([P.AU.el.paused, logged('paused from outside')], [true,1]);
  tick(200); await settle();
  assert.deepEqual([P.AU.started, P.AU.el.paused], [true,false]);
});

test('not opened yet and the window behind another: the log says what it waits for, once', ()=>{
  P.enqueueAudio(b64(mp3(SONIOX)),true,null); assert.equal(logged('has been in front'), 0);
  document.hidden=true;
  P.enqueueAudio(b64(mp3(SONIOX)),true,null); P.enqueueAudio(b64(mp3(SONIOX)),true,null);
  assert.equal(logged('has been in front'), 1);
});

test('taken over by another window: what is left to say is not said over that one', ()=>{
  const slice=b64(mp3(SONIOX)), t=P.openAudioTicket(null), next=P.openAudioTicket(null);
  opens(9); P.audioSlice(t,slice,true); P.audioSlice(next,slice,true);
  P.AU.el.currentTime=2; assert.deepEqual([P.AU.started, P.AUQ.held.size], [true,2]);
  P.hush();
  assert.deepEqual([P.AU.el.currentTime, P.AU.q.length, P.AUQ.held.size], [9,0,0]);
  P.audioSlice(t,slice,true); assert.equal(P.AU.q.length, 0);         // nor what was still on its way
  P.audioSlice(P.openAudioTicket(null),slice,true); assert.equal(P.AU.q.length+P.AU.sb.appended.length>1, true);   // taken back: it speaks again
});
