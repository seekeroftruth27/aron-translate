// What is told of a caption goes into the timeline: the pause as silence in front of the clip, so the
// voice never runs dry in it; a clip left out never reaches the speaker (player.js: audioSlice,
// closeAudioTicket, drainAudioTickets).
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B} from './browser.js';
import {playback} from './playback.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX} from './helpers.js';

const A=mp3(SONIOX,30), Bb=mp3(SONIOX,20);      // over the 0.4 s that armPad would add silence to
beforeEach(()=>{
  B.epoch=0; B.t=100000;
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  P.resetAudioTickets();
  playback();
});
/** A clip of two slices on a ticket the server has settled (`as`), and what the timeline got. */
function run(as){
  const t=P.openAudioTicket(null); Object.assign(P.AUQ.held.get(t),{told:true},as);
  P.audioSlice(t, b64(A), false); P.audioSlice(t, b64(Bb), true); P.closeAudioTicket(t);
  return P.AU.q.map(x=>x.buf.length);
}

test('silence goes in first', ()=>{
  assert.deepEqual(run({lead:0.3}), [384*13, A.length, Bb.length]);   // 0.3 s in 24 ms frames, then the clip
});

test('no gap, no silence', ()=>{
  assert.deepEqual(run({lead:0}), [A.length, Bb.length]);
});

test('a clip left out is not heard', ()=>{
  assert.deepEqual(run({drop:true}), []);
});

test('two in the order they were opened, whichever came first', ()=>{
  const one=P.openAudioTicket(null), two=P.openAudioTicket(null);
  P.audioSlice(two, b64(Bb), true); P.closeAudioTicket(two);
  assert.deepEqual(P.AU.q.length, 0);
  P.audioSlice(one, b64(A), true); P.closeAudioTicket(one);
  assert.deepEqual(P.AU.q.map(x=>x.buf.length), [A.length, Bb.length]);
});
