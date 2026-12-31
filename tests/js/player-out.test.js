// The voice's one element, as Start opens it (player.js: resetAudioTickets, initAudioOut, applySink):
// a media key does not silence it, and the usual output can be picked again after another one.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick} from './browser.js';
import {ttsOutSel} from '../../app/static/operator/dom.js';
import * as P from '../../app/static/operator/player.js';

beforeEach(()=>{
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  P.resetAudioTickets();
});

test('Start opens the voice, before there is anything to say', ()=>{
  assert.ok(P.AU.el, 'opened at Start: a window behind another opens no sound later');
});

test('a media key pauses the voice, and it goes on', ()=>{
  P.AU.started=true;
  P.AU.el.dispatchEvent(new Event('pause'));
  assert.equal(P.AU.started, false);
  assert.ok(B.timers.some(t=>t.at-B.t<=200), 'it is started again');
  tick(250);
});

test('the usual output, picked again after another one, is where the voice goes', async()=>{
  const a=P.AU.el, to=[];
  a.sinkId=''; a.setSinkId=id=>{ to.push(id); a.sinkId=id; return Promise.resolve(); };
  const pick=id=>{ if(![...ttsOutSel.options].some(o=>o.value===id)) ttsOutSel.appendChild(Object.assign(document.createElement('option'),{value:id})); ttsOutSel.value=id; };
  pick('usb'); await P.applySink(a);
  pick(''); await P.applySink(a);
  await P.applySink(a);                                      // already there: nothing to do
  assert.deepEqual(to, ['usb', '']);
});
