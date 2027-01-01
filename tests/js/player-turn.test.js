// Whose turn it is: as the voice comes to a caption the page asks the server when to say it
// (voice.next), and does as it is told (voice.turn): after so much silence, at such a pace, later,
// or not at all (app/static/shared/player.js; the server's side is aron/pace.py).
import {describe, test, before, beforeEach, afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, FakeAudio, tick} from './browser.js';
import {playback} from './playback.js';
import {chan} from '../../app/static/operator/chan.js';
import {J} from '../../app/static/operator/record.js';
import * as P from '../../app/static/operator/player.js';
import {mp3, b64, SONIOX} from './helpers.js';

const A=mp3(SONIOX,30), Bb=mp3(SONIOX,20);      // over the 0.4 s that armPad would add silence to
let seq=0, capN=0;
const sock=()=>B.sockets[B.sockets.length-1];
const say=(type,data)=>sock().say({type, seq:++seq, at:1, data});
const up=()=>{ sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq,role:'operator'}); };
const asked=()=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='sensor'&&m.name==='voice.next').map(m=>m.data);
const told=(cap,m)=>say('voice.turn',{cap,...m});
const queue=()=>P.AU.q.map(x=>x.buf.length);
const logged=t=>J.log.some(e=>e.msg.includes(t));

before(()=>{ chan.open(); up(); });
beforeEach(()=>{
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  sock().say({type:'snapshot',topic:'voice',seq:++seq,data:{open:[]}});
  P.resetAudioTickets(); playback(); J.log.length=0; sock().sent.length=0;
});
/** A caption's voice: a clip of two slices, whole unless told otherwise. */
function clip({done=true}={}){
  const cap='v.'+(++capN);
  P.capOpen(cap,P.openAudioTicket(null),()=>{});
  say('voice.audio',{cap,i:0,data:b64(A),text:'He spoke.'}); say('voice.audio',{cap,i:1,data:b64(Bb),last:true});
  if(done) say('voice.done',{cap,spoke:true});
  return cap;
}

describe('the question', ()=>{
  test('once, with what only the page can know', ()=>{
    const cap=clip();
    assert.deepEqual(asked(), [{cap, queued_s:0, rate:1, quiet_s:60}]);        // it has said nothing yet
    assert.deepEqual(queue(), []);
  });
  test('the next caption is asked for when the voice comes to it', ()=>{
    const one=clip(), two=clip();
    assert.deepEqual(asked().map(d=>d.cap), [one]);
    told(one,{lead:0,pace:1});
    const q=asked()[1];
    assert.equal(q.cap, two);
    assert.ok(Math.abs(q.queued_s-(A.length+Bb.length)/16000)<1e-3); assert.equal(q.quiet_s, 0);
  });
  test('and how long it has been quiet', ()=>{
    told(clip(),{lead:0,pace:1}); P.AU.q=[];               // said, and heard
    tick(1000+Math.ceil((A.length+Bb.length)/16)); clip();
    assert.ok(Math.abs(asked()[1].quiet_s-1)<0.01, String(asked()[1].quiet_s));
  });
  test('not of a voice that is not cut into sentences', ()=>{
    playback(false); clip();
    assert.deepEqual([asked(), queue()], [[], [A.length, Bb.length]]);
  });
});

describe('the answer', ()=>{
  test('so much silence first', ()=>{
    told(clip(),{lead:0.3,pace:1});
    assert.deepEqual(queue(), [384*13, A.length, Bb.length]);                  // 0.3 s in 24 ms frames, then the clip
  });
  test('no silence', ()=>{ told(clip(),{lead:0}); assert.deepEqual(queue(), [A.length, Bb.length]); });
  test('at such a pace', ()=>{ told(clip(),{lead:0,pace:1.08}); assert.equal(P.first.clauseRate, 1.08); });
  test('without one the pace stays', ()=>{
    told(clip(),{lead:0,pace:1.08}); told(clip(),{lead:0.08});
    assert.equal(P.first.clauseRate, 1.08);
  });
  test('later: it asks again then', ()=>{
    const cap=clip(); told(cap,{wait:0.7});
    tick(690); assert.equal(asked().length, 1);
    tick(20); assert.deepEqual(asked().map(d=>d.cap), [cap,cap]);
    assert.deepEqual(queue(), []);
    told(cap,{lead:0}); assert.deepEqual(queue(), [A.length, Bb.length]);
  });
  test('not at all, nor what is still coming of it', ()=>{
    const cap=clip({done:false}); told(cap,{drop:true,behind:31});
    say('voice.audio',{cap,i:2,data:b64(A),last:true}); say('voice.done',{cap,spoke:true});
    assert.deepEqual(queue(), []);
    const next=clip(); assert.equal(asked().pop().cap, next);
  });
  test('the rest of a caption follows it without another question', ()=>{
    const cap=clip({done:false}); told(cap,{lead:0,pace:1});
    say('voice.audio',{cap,i:2,data:b64(A),last:true,text:'And more.'});
    assert.deepEqual([asked().length, queue()], [1, [A.length, Bb.length, A.length]]);
  });
  test('about another caption is not this one\'s', ()=>{ clip(); told('v.0',{lead:0}); assert.deepEqual(queue(), []); });
});

describe('without an answer', ()=>{
  test('it is said after a second, and the log says so', ()=>{
    const cap=clip();
    tick(990); assert.deepEqual(queue(), []);
    tick(20); assert.deepEqual(queue(), [384*13, A.length, Bb.length]);
    assert.ok(logged('no word on when to say a sentence'));
    told(cap,{drop:true});                                                     // too late
    assert.equal(queue().length, 3);
  });
  test('with the link down, at once', ()=>{
    const cap=clip(); clip();
    told(cap,{wait:1});
    const old=sock(); old.onclose&&old.onclose();
    assert.equal(chan.live, false);
    tick(1000);
    assert.deepEqual(queue(), [384*13, A.length, Bb.length, 384*13, A.length, Bb.length]);
    tick(1000); up(); assert.equal(chan.live, true);
  });
});

describe('the silence that closes a clip', ()=>{
  // It goes on 0.4 s before the voice runs out (player-pad.test.js), but not while the next clip is
  // being asked about: that clip has its own pause in front of it, and the two would add up.
  let left;
  beforeEach(()=>{ told(clip(),{lead:0,pace:1}); P.AU.q=[]; left=3;
    P.AU.el=new FakeAudio(); P.AU.el.buffered={length:1, start:()=>0, end:()=>left}; });
  afterEach(()=>{ P.resetAudioTickets(); P.AU.el=null; });
  test('goes on with nothing behind it', ()=>{ left=0.4; tick(1000); assert.deepEqual(queue(), [384*13]); });
  test('waits for the answer, and is not needed when the clip goes on', ()=>{
    const cap=clip(); left=0.4; tick(900);
    assert.deepEqual(queue(), []);
    told(cap,{lead:0.3}); assert.deepEqual(queue(), [384*13, A.length, Bb.length]);
  });
  test('goes on when the clip has to wait, or is left out', ()=>{
    for(const m of [{wait:1},{drop:true,behind:31}]){
      const cap=clip(); left=0.4; tick(900); told(cap,m);
      assert.deepEqual(queue(), [384*13], JSON.stringify(m));
      told(clip(),{lead:0}); P.resetAudioTickets(); P.AU.q=[]; P.AU.tail=true;
    }
  });
});

describe('the new pace starts with its sentence', ()=>{
  // schedulePace: a sentence's pace takes effect where it starts, once what is queued ahead of it
  // has been heard. On 2026-11-29 each sentence queued behind it put it off, so while he kept
  // talking the voice never sped up: 20 sentences left out, none faster than 1x.
  let end;
  beforeEach(()=>{ end=0; P.AU.el={currentTime:0, playbackRate:1, buffered:{length:1, start:()=>0, end:()=>end}}; });
  afterEach(()=>{ P.resetAudioTickets(); tick(500); });     // back to 1x for the tests after
  test('the next sentence queued does not put it off', ()=>{
    end=5; P.schedulePace(1.1);                    // 5 s of speech ahead of it
    end=9; P.schedulePace(1.1);                    // the next sentence, 4 s further on
    P.AU.el.currentTime=5; tick(5100);             // the voice reaches the first
    assert.equal(P.first.clauseRate, 1.1); assert.equal(P.AU.el.playbackRate, 1.1);
  });
  test('each in its turn', ()=>{
    end=5; P.schedulePace(1.1);
    end=9; P.schedulePace(1.04);
    P.AU.el.currentTime=5; tick(5100); assert.equal(P.first.clauseRate, 1.1);
    P.AU.el.currentTime=9; tick(4000); assert.equal(P.first.clauseRate, 1.04);
  });
  test('nothing ahead: at once', ()=>{ end=0; P.schedulePace(1.1); assert.equal(P.first.clauseRate, 1.1); });
});
