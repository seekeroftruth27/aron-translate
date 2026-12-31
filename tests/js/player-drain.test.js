// The pause goes into the timeline as silence in front of the clip, so the voice never runs dry
// in it; a clip left out never reaches the speaker (player.js: audioSlice, closeAudioTicket,
// drainAudioTickets). holdTicket decides, as it does in the room.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B} from './browser.js';
import {caps} from '../../app/static/operator/caps.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX} from './helpers.js';

const A=mp3(SONIOX,3), Bb=mp3(SONIOX,2);
beforeEach(()=>{
  B.epoch=0; B.t=100000;
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  P.resetAudioTickets();
  caps.el_voice_mode='clauses';
});
/** A clip of two slices, whose first word he said `ago` ms before now, and what the timeline got. */
function run({ago, text, clauses=true}){
  caps.el_voice_mode=clauses?'clauses':'';
  const t=P.openAudioTicket(null, B.t-ago);
  P.audioSlice(t, b64(A), false, text); P.audioSlice(t, b64(Bb), true, null); P.closeAudioTicket(t);
  return P.AU.q.map(x=>x.buf.length);
}

test('silence goes in first', ()=>{
  const q=run({ago:5000, text:'He spoke.'});          // a finished sentence: a sentence gap after the quiet voice
  assert.deepEqual(q, [384*13, A.length, Bb.length]);   // 0.3 s in 24 ms frames, then the clip
});

test('no gap, no silence', ()=>{
  assert.deepEqual(run({ago:5000, text:'He spoke.', clauses:false}), [A.length, Bb.length]);
});

test('a clip left out is not heard', ()=>{
  assert.deepEqual(run({ago:12000+31000, text:'He spoke.'}), []);    // 31 s after its moment
});

test('a held clip waits', ()=>{
  assert.deepEqual(run({ago:0, text:'for the love of God is patient,'}), []);   // its moment is 8 s off
  assert.ok(P.AUQ.timer, 'checked again within the second');
});
