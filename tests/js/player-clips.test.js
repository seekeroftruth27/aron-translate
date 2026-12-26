// The voice where the browser cannot stream mp3 (Firefox): a clip a sentence, each after the one before
// (app/static/shared/player.js, fbPump). Whatever becomes of one clip, the next is heard.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick, settle} from './browser.js';
import {playback} from './playback.js';
import {J} from '../../app/static/operator/record.js';
import {issues} from '../../app/static/operator/health.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX} from './helpers.js';

MediaSource.isTypeSupported=()=>false;
P.takeAudioMime('audio/mpeg');
const heard=()=>B.audio.filter(a=>a.played.length), now=()=>heard().filter(a=>!a.paused && !a.ended);
/** A clip of `s` seconds comes; its element once it plays. */
async function clip(s=2){
  P.enqueueAudio(b64(mp3(SONIOX)),true,null);
  const probe=B.audio.at(-1); probe.duration=s; probe.dispatchEvent(new Event('loadedmetadata'));
  await settle(); return heard().at(-1);
}
const ends=async a=>{ a.ended=true; a.pause(); a.dispatchEvent(new Event('ended')); await settle(); };       // as a browser tells it
const pass=async ms=>{ for(;ms>0;ms-=500){ tick(Math.min(ms,500)); await settle(); } };

beforeEach(async()=>{ P.hush(); B.audio=[]; J.log.length=0; P.page.away=()=>''; playback(); await pass(500); });

test('one after the other', async()=>{
  assert.equal(P.first.fallbackMode, true);
  const a=await clip(); await clip();
  assert.deepEqual([heard().length, now()], [1,[a]]);
  await ends(a); await pass(500);
  assert.deepEqual([heard().length, now().length, a.played.length], [2,1,1]);
});

test('paused from outside this page, it goes on', async()=>{
  const a=await clip(); a.pause(); assert.equal(a.paused, true);
  await pass(500);
  assert.deepEqual([now(), J.log.filter(e=>e.msg.includes('paused from outside')).length], [[a],1]);
});

test('one that neither ends nor fails does not hold up the rest', async()=>{
  const a=await clip(2); await clip();
  await pass(6000); assert.deepEqual(now(), [a]);         // late, and perhaps still coming
  await pass(2000); assert.deepEqual([a.paused, now().length, heard().length], [true,1,2]);
});

test('one that is broken is over once, though the browser says so twice', async()=>{
  const {play}=B.audio.constructor===Array?Audio.prototype:{};
  Audio.prototype.play=function(){ Audio.prototype.play=play; this.played.push(this.src); this.dispatchEvent(new Event('error')); return Promise.reject(new Error('no')); };
  const a=await clip(); Audio.prototype.play=play;
  await clip(); await clip();
  assert.deepEqual([a.paused, now().length, heard().length], [true,1,2]);
});

test('its output is unplugged in the middle of it: silent, and heard there again', async()=>{
  const a=await clip(); assert.equal(a.muted, false);
  P.page.away=()=>'Hall'; P.rerouteAudioOut(); await settle(); assert.equal(a.muted, true);
  P.page.away=()=>''; P.rerouteAudioOut(); await settle(); assert.equal(a.muted, false);
});

test('taken over by another window: silent at once, and it stays so', async()=>{
  const a=await clip(); await clip();
  P.hush(); assert.deepEqual([a.paused, now().length], [true,0]);
  await pass(9000); assert.equal(now().length, 0);
  await clip(); assert.equal(now().length, 1);            // taken back: it speaks again
});

test('the browser holds sound back: the light says so, until it does not', async()=>{
  const {play}=Audio.prototype;
  Audio.prototype.play=()=>Promise.reject(Object.assign(new Error('not allowed'),{name:'NotAllowedError'}));
  await clip(); Audio.prototype.play=play;
  assert.match(issues().find(i=>i.key==='voice.play').text, /^The voice cannot play: not allowed/);
  await clip(); assert.equal(issues().find(i=>i.key==='voice.play'), undefined);
});
