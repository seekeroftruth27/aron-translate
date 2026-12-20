// Settings › Voice › When behind (voice.js): what the voice gives up when a fast preacher leaves it
// behind, as resolved by the engine from the keys available.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import './browser.js';
import {caps} from '../../app/static/operator/caps.js';
import {voiceFit} from '../../app/static/operator/dom.js';
import * as V from '../../app/static/operator/voice.js';

import {plan} from '../../app/static/operator/settings.js';
const help=()=>document.getElementById('fitHelp').textContent;
const opt=v=>voiceFit.querySelector('option[value="'+v+'"]');
const pick=(v,f,effective=v)=>{ plan.voice={fit:effective}; caps.voice_fit=f; voiceFit.value=v; V.reflectFit(); return V.voiceFitMode(); };
beforeEach(()=>{ caps.voice_fit={shorten:'claude', luna:true}; voiceFit.value='condense'; });

test('the three, as chosen, with both keys', ()=>{
  for(const m of ['condense','luna','late']) assert.equal(pick(m,{shorten:'claude', luna:true}), m);
  assert.equal(V.voiceFitMode(), 'late');
  pick('condense',{shorten:'claude', luna:true});
  assert.equal(V.voiceFitMode(), 'condense');
  assert.match(help(), /said shorter past 6 s behind; past 12 s, what matters least left out/);
});

test('it starts at Say it shorter', ()=>{
  const fresh=document.getElementById('voiceFit');
  assert.equal(fresh.options[0].value, 'condense');
});

test('without an OpenAI key: shorter, and nothing left out before 30 s; Luna cannot be picked', ()=>{
  assert.equal(pick('condense',{shorten:'claude', luna:false}), 'condense');
  assert.match(help(), /nothing left out before 30 s/);
  assert.equal(opt('luna').disabled, true);
  assert.equal(pick('luna',{shorten:'claude', luna:false},'late'), 'late');
  assert.match(help(), /needs an OpenAI key/);
});

test('with only an OpenAI key, Terra shortens and Luna leaves out', ()=>{
  assert.equal(pick('condense',{shorten:'openai', luna:true}), 'condense');
  assert.equal(opt('condense').disabled, false);
});

test('with no key for a shortener it falls back a step, and says so', ()=>{
  assert.equal(pick('condense',{shorten:null, luna:true},'luna'), 'luna');
  assert.equal(opt('condense').disabled, true);
  assert.match(help(), /needs an Anthropic or OpenAI key/);
  assert.equal(pick('condense',{},'late'), 'late');
});
