// The chips at the top of the operator page (app/static/operator/lights.js): a service for each key that is in use,
// and how it is doing. Which those are comes from the server: the settings' plan (aron/service.py keys) and what was
// paid for in the last minutes (scripts/costs.py used).
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle, tick} from './browser.js';
import {modelSel} from '../../app/static/operator/dom.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {takeSettings} from '../../app/static/operator/settings.js';
import {J} from '../../app/static/operator/record.js';
import {RT} from '../../app/static/operator/latency.js';
import * as listen from '../../app/static/operator/listen.js';
import * as K from '../../app/static/operator/lights.js';
import '../../app/static/operator/status.js';
import '../../app/static/operator/transcript.js';

let seq=0;
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const ev=(type,data)=>sock().say({type, seq:++seq, at:1, data});
const chip=key=>document.querySelectorAll('.lights .pill').find(c=>c.dataset.service===key);
/** The chips shown: [name, light, what stands beside the name]. */
const chips=()=>document.querySelectorAll('.lights .pill').filter(c=>!c.classList.contains('hide'))
  .map(c=>[c.childNodes[1].textContent, c.querySelector('.dot').className.replace(/^dot ?/,''), c.querySelector('.lq').textContent]);
const names=()=>chips().map(c=>c[0]);
/** The settings are these: whose key does what. */
const uses=(keys,more={})=>takeSettings({values:{langs:'en,ro',ears:[]}, plan:{keys, voice:{languages:['en','ro']}, ...more}});
/** What was paid for in the last minutes. */
const paid=used=>ev('status.cost',{session:{}, cost:{total:0.11, lines:{Soniox:0.11}, unpriced:[], as_of:'2026-10-10'}, used});
const wrong=issues=>ev('status.health',{issues:issues.map(([key,level,text])=>({key,level,text,hint:'',since:1}))});
const ALL={elevenlabs:['tts'], soniox:['stt'], openai:['router','llm']};

before(()=>{
  Object.assign(caps,{stt_stream:true, tts:true, router_model:'gpt-6-luna', soniox_model:'stt-rt-v6', ears:[]});
  for(const id of ['gpt-6.1-terra-fast','claude-haiku-5-5']){ const o=document.createElement('option'); o.value=id; modelSel.appendChild(o); }
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
});
beforeEach(()=>{
  if(listen.listening) listen.stop();
  ev('transcript.state',{listening:false, session:null, audio:false});
  Object.assign(caps,{model_pins:[], model_slow:[]}); modelSel.value='gpt-6.1-terra-fast';
  for(const part of ['stt','llm','tts']) K.setLight(part);
  Object.assign(RT,{checks:0,slow:0,sent:0}); wrong([]); paid({}); uses(ALL);
});
/** This page listens, and the server has its stream. */
async function start(){
  await listen.start(); await settle();
  const audio=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1); audio.up(); audio.say({engine:true});
}

test('a service for each key in use, always in one order; idle before the service', ()=>{
  assert.deepEqual(chips(), [['Soniox','',''],['OpenAI','',''],['ElevenLabs','','']]);
  uses({soniox:['stt'], anthropic:['llm'], elevenlabs:['tts']}); assert.deepEqual(names(), ['Soniox','Anthropic','ElevenLabs']);
  uses({soniox:['stt','tts']}); assert.deepEqual(names(), ['Soniox']);                       // it hears, translates and speaks: one chip
  uses({soniox:['stt'], gemini:['ear'], xai:['llm']}); assert.deepEqual(names(), ['Soniox','Google','xAI']);
});

test('while listening each has its light', async()=>{
  await start();
  assert.deepEqual(chips(), [['Soniox','live',''],['OpenAI','live',''],['ElevenLabs','','']]);     // the Router checks; nothing was said yet
  J.id='session-2026-12-25_10-00-00';
  ev('transcript.state',{listening:true, session:J.id, client:chan.client, audio:true, stream:{state:'live',text:''}});
  K.setLight('tts','live','synthesizing');
  ev('transcript.note',{light:['error','HTTP 429']});
  assert.deepEqual(chips(), [['Soniox','live',''],['OpenAI','error',''],['ElevenLabs','live','']]);  // the worst of what a key does
  assert.match(chip('openai').title, /Translator: gpt-6\.1-terra-fast · HTTP 429/);
  ev('transcript.note',{light:['live','gpt-6.1-terra-fast responding']});
  assert.doesNotMatch(chip('openai').title, /responding/);                                          // that it works says the light
  listen.stop();
  ev('transcript.state',{listening:false, session:J.id, client:chan.client, audio:false});
  ev('transcript.note',{light:['live','gpt-6.1-terra-fast responding']});                           // the call that was out as Stop was pressed
  assert.deepEqual(chips().map(c=>c[1]), ['','','']);
});

test('what a chip says of its key', ()=>{
  ev('status.latency',{stages:{stt:{last:210,avg:210,n:9}, route:{last:180,avg:180,n:9}, mt:{last:540,avg:540,n:3}}, reasons:{}, words:{}, window:30,
                       cache:{model:'gpt-6.1-terra-fast',n:3,hits:2,reported:3,last:{state:'hit',read:400,prompt:600}}});
  Object.assign(RT,{checks:40,sent:3,slow:1}); tick(500);
  assert.equal(chip('soniox').title, 'Speech-to-text: stt-rt-v6 · lag 210ms');
  assert.equal(chip('openai').title, 'Decision Router: gpt-6-luna · check 180ms · sent on 3/40 · late 1\nTranslator: gpt-6.1-terra-fast · first word 540ms · from cache 67%');
});

test('what asks only now and then is there while it is paid for, and not after Stop', async()=>{
  const used={soniox:['Soniox'], openai:['Router','Translator','Punctuation'], anthropic:['Voice shortener'], xai:['Translator']};
  paid(used); assert.deepEqual(names(), ['Soniox','OpenAI','ElevenLabs']);
  await start();
  paid(used); assert.deepEqual(chips()[2], ['Anthropic','live','']);                                // xAI's model was changed for another: gone at once
  assert.deepEqual(names(), ['Soniox','OpenAI','Anthropic','ElevenLabs']);
  assert.equal(chip('anthropic').title, 'Used for: keeping the voice on time');
  assert.match(chip('openai').title, /\nAlso: full stops between captions$/);
  paid({...used, anthropic:undefined}); assert.deepEqual(names(), ['Soniox','OpenAI','ElevenLabs']);
});

test('an ear says nothing of itself, nor does the service of another window: that they are paid for does', async()=>{
  uses({soniox:['stt'], gemini:['ear']});
  await start(); assert.deepEqual(chips()[1], ['Google','','']);
  paid({soniox:['Soniox'], gemini:['Extra ears']}); assert.deepEqual(chips()[1], ['Google','live','']);
  listen.stop();
  ev('transcript.state',{listening:true, session:'session-2026-12-25_11-00-00', client:'another', audio:true});
  paid({soniox:['Soniox'], gemini:['Extra ears']});
  assert.deepEqual(chips(), [['Soniox','live',''],['Google','live','']]);
});

test('a key that is refused is not green', async()=>{
  await start(); K.setLight('tts','live','synthesizing');
  wrong([['router','warn','The lines are not being checked: OpenAI does not accept the key'],['voice','error','The voice is failing: 401'],['input','error','No sound is coming in']]);
  assert.deepEqual(chips(), [['Soniox','live',''],['OpenAI','held',''],['ElevenLabs','error','']]);
  assert.match(chip('openai').title, /Decision Router: gpt-6-luna · The lines are not being checked/);
  wrong([]);
  assert.deepEqual(chips().map(c=>c[1]), ['live','live','live']);
});

test('the Router too late too often, and captions waiting for the translator', async()=>{
  await start();
  Object.assign(RT,{checks:20,slow:3}); K.renderServices();
  assert.deepEqual(chips()[1], ['OpenAI','held','']);
  RT.slow=1;
  for(const [waiting,says] of [[2,''],[4,'4 waiting'],[0,'']]){
    ev('transcript.state',{listening:true, session:null, client:chan.client, audio:true, waiting}); tick(500);
    assert.equal(chips()[1][2], says);
  }
});

test('a model that has changed or slowed down since it was measured, where it is in use', ()=>{
  Object.assign(caps,{model_pins:[{model:'claude-haiku-5-5',status:'drifted',detail:'another date'}], model_slow:[{model:'gpt-6-luna',p50:1.4,baseline:0.3}]});
  K.renderServices();
  assert.equal(chips()[1][1], 'held');
  assert.match(chip('openai').title, /gpt-6-luna is slow: 1\.4 s for a caption, measured at 0\.3 s/);
  modelSel.value='claude-haiku-5-5'; uses({soniox:['stt'], anthropic:['llm']});
  assert.deepEqual(chips(), [['Soniox','',''],['Anthropic','held','']]);
  assert.match(chip('anthropic').title, /claude-haiku-5-5 drifted: another date/);
});

test('the spend stands beside them', ()=>{
  paid({}); assert.equal(document.getElementById('costBox').textContent, '≈ $0.11');
  assert.match(document.getElementById('costBox').title, /Soniox {2}\$0\.11/);
});
