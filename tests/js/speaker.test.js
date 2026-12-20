// Who is speaking, by voiceprint (app/static/operator/speaker.js): the voiceprint model over every
// 4 s of the room that YAMNet calls speech, sent to the server as a reading (aron/speaker.py); the
// print of a capture or a Learn; and who the server says is speaking, at the top of the page.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import {plan} from '../../app/static/operator/settings.js';
import {caps} from '../../app/static/operator/caps.js';
import {J} from '../../app/static/operator/record.js';
import * as S from '../../app/static/operator/sensors.js';
import * as VP from '../../app/static/operator/speaker.js';
import * as V from '../../app/static/operator/voice.js';

const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const readings=()=>sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='sensor'&&m.name==='voiceprint').map(m=>m.data);
const $=id=>document.getElementById(id);
let yam={music:0.02, speech:0.9}, vpRuns=0, lastLen=0;
const PRINT=Float32Array.from({length:512},(_,i)=>(i%2?1:-1)/Math.sqrt(512));

before(async()=>{
  const o=document.createElement('option'); o.value='eleven_v4'; o.dataset.provider='elevenlabs';
  $('ttsProv').appendChild(o); $('ttsProv').value=o.value;
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
  globalThis.ort={Tensor:class{ constructor(t,d,dims){ this.data=d; this.dims=dims; } },
    InferenceSession:{create:async url=>url.includes('voiceprint')
      ? {inputNames:['waveform'], outputNames:['print'], run:async f=>{ vpRuns++; lastLen=f.waveform.dims[1]; return {print:{data:PRINT, dims:[1,512]}}; }}
      : {inputNames:['waveform'], outputNames:['scores'], run:async()=>{ const d=new Float32Array(521); d[132]=yam.music; d[0]=yam.speech;
                                                                         return {scores:{data:d, dims:[1,521]}}; }}}};
  caps.voiceprint='voiceprint-campp.onnx';
  await S.mdLoad();
  await VP.vpLoad();
});
beforeEach(()=>{ sock().sent.length=0; S.mdReset(); VP.vpReset(); yam={music:0.02, speech:0.9}; vpRuns=0; });

/** `seconds` of a voice at `rate`, in 0.1 s frames, to YAMNet and the voiceprint as listen.js feeds them. */
async function hear(seconds, rate=48000, amp=0.05){
  for(let s=0;s<seconds*10;s++){
    const f=new Float32Array(rate/10);
    for(let i=0;i<f.length;i++) f[i]=amp*Math.sin(2*Math.PI*150*i/rate);
    B.t+=100;
    S.mdFeed(f, rate); VP.vpFeed(f, rate);
    await settle(2);
  }
}

test('a reading every 4 s of speech, its print as 512 int8 in base64', async()=>{
  await hear(12.05);
  const r=readings();
  assert.equal(r.length, 3);
  assert.equal(lastLen, 64000);                                   // 4 s at 16 kHz
  const bytes=Buffer.from(r[0].p,'base64');
  assert.equal(bytes.length, 512);
  assert.equal(new Int8Array(bytes.buffer,bytes.byteOffset,512)[0], Math.round(-256/Math.sqrt(512)));
  assert.ok(r[0].speech>0.5 && r[0].music<0.5 && r[0].db>-50, JSON.stringify(r[0]));
});

test('no reading, and no run, over music or a quiet room', async()=>{
  yam={music:0.9, speech:0.05};
  await hear(8.05);
  yam={music:0.02, speech:0.9}; S.mdReset(); VP.vpReset();
  await hear(8.05, 48000, 0.001);                                   // -60 dB
  assert.equal(readings().length, 0);
  assert.equal(vpRuns, 0);
});

test('a 44.1 kHz input is still 16000 samples a second: the voice not pitched up', async()=>{
  await hear(8.05, 44100);
  assert.equal(readings().length, 2);
});

test('a capture: its print from the speech in it, and refused when the band was under it', async()=>{
  const clip=new Float32Array(30*48000).map((_,i)=>0.05*Math.sin(2*Math.PI*150*i/48000));
  let got=await VP.printOfClip(clip, 48000);
  assert.equal(got.speech_s, 30);                                   // 14 windows of 4 s, every 2 s
  assert.equal(got.print.length, 512);
  assert.ok(Math.abs(got.print.reduce((a,v)=>a+v*v,0)-1)<1e-3);
  yam={music:0.9, speech:0.1};
  got=await VP.printOfClip(clip, 48000);
  assert.deepEqual([got.print, got.speech_s], [null, 0]);
});

test('who is speaking, at the top of the page, whether or not the voice speaks as him', ()=>{
  $('voiceprintMatch').checked=false;
  const voices={elevenlabs:'amosVoice00000000001', soniox:null};
  VP.takeHearing({who:'Pastor Amos Hill', id:'a1', voices, score:0.78, prints:3});
  assert.equal($('lpWho').classList.contains('hide'), false);
  assert.equal($('whoName').textContent, 'Pastor Amos Hill');
  assert.equal($('whoDot').className, 'dot');                      // shown, the voice picked speaks
  assert.match($('matchHelp').textContent, /Hearing Pastor Amos Hill/);
  $('voiceprintMatch').checked=true; VP.reflectMatch();
  assert.equal($('whoDot').className,'dot','the change has not reached the engine yet');
  plan.voice={match:true}; VP.reflectMatch();
  assert.equal($('whoDot').className, 'dot live');
  assert.match($('matchHelp').textContent, /the voice speaks as him/);
  VP.takeHearing({who:'Guest', id:'b2', voices:{elevenlabs:null, soniox:null}, score:0.7, prints:3});   // named, no voice chosen
  assert.equal($('whoDot').className, 'dot');
  assert.match($('matchHelp').textContent, /no ElevenLabs voice chosen for him/);
  VP.takeHearing({who:null, id:null, voices:null, score:null, prints:3});
  assert.equal($('lpWho').classList.contains('hide'), true);
  assert.equal(J.events.some(e=>e.kind==='hearing'),false,'a watching tab must not duplicate engine events');
});

const SPEAKERS=[
  {id:'a1', name:'Pastor Amos', voices:{elevenlabs:'el-amos', soniox:null}, added:'2026-11-01T11:16:46', from:'capture', speech_s:28},
  {id:'b2', name:'Adam Stone', voices:{elevenlabs:null, soniox:null}, added:'2026-12-07T10:00:00', from:'learn', speech_s:20}];
function serveTable(){
  let table=JSON.parse(JSON.stringify(SPEAKERS)); const calls=[];
  B.answer=(url,o)=>{
    if(url.startsWith('/voices?provider=soniox')) return {voices:[{voice_id:'Adrian', name:'Adrian'}, {voice_id:'Maria', name:'Maria'}]};
    if(url.startsWith('/voices')) return {voices:[{voice_id:'el-amos', name:'Pastor Amos · 01 Nov 11:16', cloned:true}, {voice_id:'el-adam', name:'Adam Stone'}]};
    if(url.startsWith('/voiceprints')){
      const m=(o.method||'GET').toUpperCase(), b=o.body?JSON.parse(o.body):null;
      calls.push([m, url, b]);
      if(m==='PATCH') table=table.map(r=>r.id!==b.id?r:{...r, ...(b.name?{name:b.name}:{}), voices:{...r.voices, ...(b.voices||{})}});
      if(m==='DELETE') table=table.filter(r=>!url.endsWith('id='+r.id));
      if(m==='POST'){ table.push({id:'c3', name:b.name||'2026-12-08 18:42', voices:{elevenlabs:null, soniox:null, ...b.voices}, from:b.from, speech_s:b.speech_s}); return {ok:true, id:'c3', speakers:table}; }
      return {model:'campp-en-voxceleb-16k', speakers:table};
    }
  };
  return calls;
}
const rows=()=>$('printRows').querySelectorAll('tr').filter(r=>r.dataset.id);

test('the table: each speaker under his own name, with an ElevenLabs and a Soniox voice', async()=>{
  serveTable();
  VP.takeHearing(null);                                            // the server has not said yet
  await VP.vpStart(); await settle(5);
  assert.equal($('printWrap').style.display, '');
  const r=rows();
  assert.deepEqual(r.map(x=>x.querySelector('input').value), ['Pastor Amos', 'Adam Stone']);
  const [el, sx]=r[0].querySelectorAll('select');
  assert.equal(el.value, 'el-amos');
  assert.deepEqual(el.options.map(o=>o.textContent), ['— none —', '◉ Pastor Amos · 01 Nov 11:16', 'Adam Stone']);
  assert.equal(sx.value, '');
  assert.deepEqual(sx.options.map(o=>o.value), ['', 'Adrian', 'Maria']);
  assert.match(r[1].querySelector('.meta').textContent, /learned · 20 s of speech/);
  assert.match($('matchHelp').textContent, /Knows 2 speakers/);
  const th=$('printTable').querySelectorAll('th');
  assert.match(th[0].textContent, /CAM\+\+ voiceprint/);
});

test('a voice chosen for a speaker, a name changed, a speaker forgotten: each goes to the server', async()=>{
  const calls=serveTable();
  await VP.refreshPrints(); await VP.voicesChanged(); await settle(5);
  let sx=rows()[1].querySelectorAll('select')[1];
  sx.value='Maria'; sx.dispatchEvent(new Event('change')); await settle(5);
  assert.deepEqual(calls.at(-1), ['PATCH', '/voiceprints', {id:'b2', voices:{soniox:'Maria'}}]);
  assert.equal(rows()[1].querySelectorAll('select')[1].value, 'Maria');
  const name=rows()[1].querySelector('input');
  name.focus(); name.value='  Guest   preacher '; name.dispatchEvent(new Event('blur')); name.blur(); await settle(5);
  assert.deepEqual(calls.at(-1), ['PATCH', '/voiceprints', {id:'b2', name:'Guest preacher'}]);
  assert.equal(rows()[1].querySelector('input').value, 'Guest preacher');
  rows()[0].querySelector('button').click(); await settle(5);
  assert.deepEqual(calls.at(-1).slice(0,2), ['DELETE', '/voiceprints?id=a1']);
  assert.deepEqual(rows().map(x=>x.dataset.id), ['b2']);
});

test('the table is not rebuilt under a name being typed', async()=>{
  serveTable();
  await VP.refreshPrints(); await settle(5);
  const name=rows()[0].querySelector('input');
  name.focus(); name.value='Pastor Al';
  VP.takeHearing({who:'Adam Stone', id:'b2', voices:{elevenlabs:null, soniox:null}, score:0.7, prints:2});
  assert.equal(rows()[0].querySelector('input'), name);            // the same box, still his
  name.blur();
  VP.takeHearing({who:null, id:null, voices:null, score:null, prints:2});
});

test('Learn: it says whether sound is coming in, Stop ends it, and the speaker is kept under the date until renamed', async()=>{
  const calls=serveTable();
  await VP.refreshPrints(); await settle(5);
  const asked=[], askName=globalThis.prompt; globalThis.prompt=q=>{ asked.push(q); return 'Adam Stone'; };
  try{
    $('printLearn').click(); await settle(10);
    assert.equal($('printLearn').textContent, 'Stop');
    const node=B.nodes.at(-1), feed=async(secs,amp)=>{
      for(let k=0;k<secs*10;k++){ node.port.onmessage({data:new Float32Array(4800).map((_,i)=>amp*Math.sin(2*Math.PI*150*i/48000))}); }
      await settle(2);
    };
    await feed(2, 0);
    assert.match($('printMsg').textContent, /no sound is coming in/);
    await feed(14, 0.05);
    assert.match($('printMsg').textContent, /sound is coming in · Stop when he has said enough/);
    $('printLearn').click(); await settle(30);                        // Stop at 16 s, of the 30
    assert.equal($('printLearn').textContent, 'Learn a speaker');
    const post=calls.find(c=>c[0]==='POST');
    assert.equal(post[2].name, undefined);                            // the server names him by the date
    assert.deepEqual(asked, []);
    assert.equal(post[2].from, 'learn');
    assert.deepEqual(post[2].voices, {});
    assert.equal(post[2].print.length, 512);
    assert.match($('printMsg').textContent, /kept as 2026-12-08 18:42\. Type his name over it/);
    assert.deepEqual(rows().map(x=>x.querySelector('input').value), ['Pastor Amos', 'Adam Stone', '2026-12-08 18:42']);
    assert.equal(document.activeElement, rows()[2].querySelector('input'));   // ready to be typed over
    document.activeElement.blur();
  }finally{ globalThis.prompt=askName; }
});

test('Learn stopped before 12 s of speech keeps nothing, and says why', async()=>{
  const calls=serveTable();
  $('printLearn').click(); await settle(10);
  const node=B.nodes.at(-1);
  for(let k=0;k<50;k++) node.port.onmessage({data:new Float32Array(4800).map((_,i)=>0.05*Math.sin(2*Math.PI*150*i/48000))});
  $('printLearn').click(); await settle(30);
  assert.match($('printMsg').textContent, /Only 4 s of speech in 5 s/);
  assert.equal(calls.filter(c=>c[0]==='POST').length, 0);
});

test("Soniox's built-in voices not listed: said on the health light, the picker keeps what it had, and it asks again", async()=>{
  const H=await import('../../app/static/operator/health.js');
  let fail=false;
  B.answer=url=>url.startsWith('/voices?provider=soniox')
    ? (fail ? {voices:[{voice_id:'sx-clone', name:'yours truly', cloned:true}], error:'Read timed out'}
            : {default:{voice_id:'Maria'},voices:[{voice_id:'sx-clone', name:'yours truly', cloned:true}, {voice_id:'Adrian', name:'Adrian'}, {voice_id:'Maria', name:'Maria'}]})
    : {};
  await V.fetchVoices('soniox'); await settle(3);
  assert.deepEqual($('sxVoice').options.map(o=>o.value), ['sx-clone', 'Adrian', 'Maria']);
  assert.equal($('sxVoice').value, 'Maria');   // the server's default can be anywhere in the roster
  fail=true;
  await V.fetchVoices('soniox'); await settle(3);
  assert.deepEqual($('sxVoice').options.map(o=>o.value), ['sx-clone', 'Adrian', 'Maria']);   // not cut to the clone
  assert.ok(H.issues().some(i=>i.key==='voices.soniox' && /Read timed out/.test(i.text)));
  fail=false;
  const retry=B.timers.filter(t=>t.at===B.t+20000 && t.every==null);  // asked again 20 s on
  assert.equal(retry.length, 1);
  B.timers=B.timers.filter(t=>t!==retry[0]); retry[0].fn(); await settle(10);
  assert.ok(!H.issues().some(i=>i.key==='voices.soniox'));
});

test('a soundcheck identifies the selected clone without submitting synthesis parameters',async()=>{
  const o=document.createElement('option'); o.value='clone'; o.dataset.cloned='1';
  $('elVoice').appendChild(o); $('elVoice').value='clone';
  await V.testCapturedVoice();
  const call=B.fetches.filter(c=>c.url==='/speak').at(-1);
  assert.deepEqual(JSON.parse(call.body),{soundcheck:'clone'});
});
