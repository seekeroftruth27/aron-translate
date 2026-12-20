// The voiceprint model in a worker (app/static/operator/speaker-worker.js), as speaker.js talks to
// it: the model loaded there, each 4 s window handed over and its print back.
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import * as S from '../../app/static/operator/sensors.js';

const PRINT=Float32Array.from({length:512},(_,i)=>(i%3?1:-1)/Math.sqrt(512));
const sent=[];
globalThis.Worker=class{
  constructor(url){ this.url=url; }
  postMessage(m,transfer){
    sent.push({m, transfer});
    setImmediate(()=>this.onmessage({data:m.load?{ready:true}:{id:m.id, print:PRINT, ms:123}}));
  }
  terminate(){ this.dead=true; }
};
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const readings=()=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='sensor'&&m.name==='voiceprint').map(m=>m.data);

before(async()=>{
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
  globalThis.ort={Tensor:class{ constructor(t,d,dims){ this.data=d; this.dims=dims; } },
    InferenceSession:{create:async()=>({inputNames:['waveform'], outputNames:['scores'],
      run:async()=>{ const d=new Float32Array(521); d[0]=0.9; return {scores:{data:d, dims:[1,521]}}; }})}};
  caps.voiceprint='voiceprint-campp.onnx';
  await S.mdLoad();
});

test('no saved speakers leaves the model idle until the first Learn', async()=>{
  const VP=await import('../../app/static/operator/speaker.js');
  B.answer=url=>url==='/voiceprints'?{speakers:[]}:undefined;
  await VP.vpStart();
  assert.equal(VP.vpState,'idle');
  assert.equal(sent.length,0);
  assert.equal(B.fetches.some(c=>c.url.startsWith('/voices')),false);
  const learning=VP.learnVoice();
  assert.equal(VP.vpState,'loading');
  await VP.vpLoad();
  assert.equal(sent.length,1,'a concurrent load uses the same worker');
  await settle(5);
  await VP.learnVoice();   // stop the short take without enrolling a speaker
  await learning;
});

test('the model loads in the worker, and each window goes there and its print comes back', async()=>{
  const VP=await import('../../app/static/operator/speaker.js');
  await VP.vpLoad();
  assert.equal(VP.vpState, 'ready');
  assert.deepEqual(sent[0].m, {load:'/models/voiceprint-campp.onnx', wasm:'/vad/'});
  for(let s=0;s<41;s++){
    const f=new Float32Array(4800).fill(0).map((_,i)=>0.05*Math.sin(2*Math.PI*150*i/48000));
    B.t+=100; S.mdFeed(f,48000); VP.vpFeed(f,48000); await settle(3);
  }
  const run=sent.find(x=>x.m.run);
  assert.equal(run.m.run.length, 64000);
  assert.deepEqual(run.transfer, [run.m.run.buffer]);            // handed over, not copied
  assert.equal(readings().length, 1);
  assert.equal(VP.vpMs, 123);                                     // the worker's own time
});
