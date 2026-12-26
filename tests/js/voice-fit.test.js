// Settings › Voice › When behind (voice.js): what the voice gives up when a fast preacher leaves it
// behind, as resolved by the engine from the keys available.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import './browser.js';
import {caps} from '../../app/static/operator/caps.js';
import {voiceFit} from '../../app/static/operator/dom.js';
import * as V from '../../app/static/operator/voice.js';

import {plan, reflectKnobs} from '../../app/static/operator/settings.js';
const help=()=>document.getElementById('fitHelp').textContent;
const opt=v=>voiceFit.querySelector('option[value="'+v+'"]');
const pick=(v,f,effective=v)=>{ plan.voice={fit:effective}; caps.voice_fit=f; voiceFit.value=v; V.reflectFit(); return V.voiceFitMode(); };
beforeEach(()=>{ caps.voice_fit={shorten:'claude', luna:true}; voiceFit.value='condense'; });

test('the three, as chosen, with both keys', ()=>{
  for(const m of ['condense','luna','late']) assert.equal(pick(m,{shorten:'claude', luna:true}), m);
  assert.equal(V.voiceFitMode(), 'late');
  pick('condense',{shorten:'claude', luna:true});
  assert.equal(V.voiceFitMode(), 'condense');
  assert.equal(help(), 'For fast speakers (180+ words per minute): summarize or start dropping packets');
});

test('it starts at Summarize', ()=>{
  const fresh=document.getElementById('voiceFit');
  assert.equal(fresh.options[0].value, 'condense');
});

test('without an OpenAI key: it summarizes, and says what the filler needs; Luna cannot be picked', ()=>{
  assert.equal(pick('condense',{shorten:'claude', luna:false}), 'condense');
  assert.match(help(), /: summarize \(dropping filler needs an OpenAI key\)$/);
  assert.equal(opt('luna').disabled, true);
  assert.equal(pick('luna',{shorten:'claude', luna:false},'late'), 'late');
  assert.equal(help(), 'Needs an OpenAI key, until then it drops what is 30 s late');
});

test('with only an OpenAI key, Terra shortens and Luna leaves out', ()=>{
  assert.equal(pick('condense',{shorten:'openai', luna:true}), 'condense');
  assert.equal(opt('condense').disabled, false);
});

test('with no key for a shortener it falls back a step, and says so', ()=>{
  assert.equal(pick('condense',{shorten:null, luna:true},'luna'), 'luna');
  assert.equal(opt('condense').disabled, true);
  assert.equal(help(), 'Needs an Anthropic or OpenAI key, until then it drops filler');
  assert.equal(pick('condense',{},'late'), 'late');
});

test('the Sentence wait shown is the one the voice keeps, with the time the tags need', ()=>{
  const wait=document.getElementById('voiceDelay'), about=()=>[document.getElementById('delayV').textContent, document.getElementById('delayHelp').textContent];
  wait.dataset.saved='1'; wait.value='6';
  plan.voice={delay_s:6, styled:false}; reflectKnobs();
  assert.deepEqual(about(), ['6 s','Better TTS quality, more latency']);
  plan.voice={delay_s:10, styled:true}; reflectKnobs();
  assert.deepEqual(about(), ['10 s','Expression tags need at least 10 s']);
});
