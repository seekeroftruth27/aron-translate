// What the detectors hear in the raw microphone (app/static/operator/sensors.js): the readings
// they send the server's Mic. A praying room is told from one voice by how deeply the loudness
// dips between syllables and how clean the pitch is; music by YAMNet's music and speech classes.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import * as S from '../../app/static/operator/sensors.js';

const SR=16000;
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const readings=name=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='sensor'&&m.name===name).map(m=>m.data);
let seed=1;
const noise=()=>{ seed=(seed*1103515245+12345)%2147483648; return seed/1073741824-1; };
/** `seconds` of a sound, sample by sample, to the prayer detector in 0.1 s frames. */
function feed(seconds, sample){
  for(let s=0;s<seconds*10;s++){
    const f=new Float32Array(SR/10);
    for(let i=0;i<f.length;i++){ B.t+=1000/SR; f[i]=sample(s*f.length+i); }
    S.pgFeed(f, SR);
  }
}
// One voice: a 150 Hz voice with its harmonics, in syllables four times a second.
const voice=amp=>n=>((n%4000)<2000?1:0)*amp*[1,2,3,4,5].reduce((a,k)=>a+Math.sin(2*Math.PI*150*k*n/SR)/k,0);
// A room praying aloud: no gaps between syllables, no one pitch.
const room=amp=>()=>amp*noise();

before(()=>{ chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'}); });
beforeEach(()=>{ sock().sent.length=0; S.pgReset(); seed=1; });

test('one voice dips between its syllables and has a clean pitch', ()=>{
  feed(6, voice(0.3));
  const r=readings('prayer').at(-1);
  assert.ok(r.depth>0.8 && r.harm>0.6, JSON.stringify(r));
});

test('a praying room does neither', ()=>{
  feed(6, room(0.3));
  const r=readings('prayer').at(-1);
  assert.ok(r.depth<0.5 && r.harm<0.5, JSON.stringify(r));
});

test('a reading a second, once two seconds are in', ()=>{
  feed(6, voice(0.3));
  assert.equal(readings('prayer').length, 5);                  // at 2, 3, 4, 5 and 6 s
});

test('silence is not judged, but its level is said', ()=>{
  feed(3, ()=>0);
  const r=readings('prayer').at(-1);
  assert.deepEqual([r.depth, r.harm, r.db<-100], [null, null, true]);
});

test('the floor follows the feed', ()=>{
  // A window far quieter than this feed's loud ones is not judged, however loud the feed is.
  for(const amp of [0.3, 0.003]){
    S.pgReset();
    feed(12, room(amp));
    assert.notEqual(readings('prayer').at(-1).depth, null, amp);
    feed(4, room(amp/100));
    assert.equal(readings('prayer').at(-1).depth, null, amp);
  }
});

test('music: the share of the music and speech classes, every half second', async()=>{
  let score={music:0.9, speech:0.05}, runs=0;
  const emb=new Float32Array(2*1024);
  for(let i=0;i<1024;i++){ emb[i]=i%3?0:2; emb[1024+i]=i%3?0:4; }        // frames 2 and 4: their mean is 3
  emb[5]=0; emb[1024+5]=6;                                                // and 3 at 5 too, from one frame
  globalThis.ort={Tensor:class{ constructor(t,d,dims){ this.data=d; this.dims=dims; } },
    InferenceSession:{create:async()=>({inputNames:['waveform'], outputNames:['scores','embeddings'],
      run:async()=>{ runs++; const d=new Float32Array(2*521); for(const f of [0,1]){ d[f*521+132]=score.music; d[f*521+0]=score.speech; }
                     d[521+167]=0.4; d[160]=0.2;                          // a hi-hat in one frame, a snare in the other
                     return {scores:{data:d, dims:[2,521]}, embeddings:{data:emb, dims:[2,1024]}}; }})}};
  await S.mdLoad();
  S.mdReset();
  const frame=()=>S.mdFeed(new Float32Array(4800).fill(0.01), 48000);     // 0.1 s at 48 kHz
  const hear=async seconds=>{ for(let s=0;s<seconds*10;s++){ frame(); await settle(1); } };
  await hear(1.5);
  assert.deepEqual(readings('music').map(r=>[+r.music.toFixed(2), +r.speech.toFixed(2)]), [[0.9,0.05],[0.9,0.05]]);   // its first second, then each half
  // For Gate music on Loose: the most any drum class gave, and the embedding packed a byte a number.
  const r=readings('music').at(-1);
  assert.equal(+r.drums.toFixed(2), 0.4);
  assert.equal(r.top, 3);
  const bytes=[...atob(r.emb)].map(c=>c.charCodeAt(0));
  assert.equal(bytes.length, 1024);
  assert.deepEqual(bytes.slice(0, 7), [255, 0, 0, 255, 0, 255, 255]);
  score={music:0.01, speech:0.02};                              // neither clears YAM_MIN_CONF: said all the same
  await hear(0.5);
  assert.equal(readings('music').at(-1).music.toFixed(2), '0.01');
  assert.equal(runs, 3);
  // A run still going when the next is due: that one is skipped, never queued.
  for(let s=0;s<10;s++) frame();
  await settle();
  assert.equal(runs, 4);
});
