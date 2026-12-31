// The operator page as a whole (app/static/operator/main.js): every module loads, the page
// starts as index.html has it start, and its buttons and keys do what they say.
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {B, tick, settle, OPERATOR} from './browser.js';

const CAPS={languages:{en:'English', ro:'Romanian'}, target_languages:['en','ro'], heard_languages:['en','ro'],
            tts:true, stt:true, stt_stream:true, tts_providers:[{id:'soniox'}]};
before(async()=>{
  B.answer=url=>url.startsWith('/caps') ? CAPS : undefined;
  await import('../../app/static/operator/main.js');
  await settle(); tick(100); await settle();
});

test('every module is in window.aron', ()=>{
  const files=fs.readdirSync(OPERATOR).filter(f=>f.endsWith('.js') && !['main.js','pcm-tap.js','speaker-worker.js'].includes(f)).map(f=>path.basename(f,'.js'));
  assert.deepEqual(Object.keys(window.aron).sort(), files.sort());
});

test('it asks the server what it offers, then opens its socket', ()=>{
  const asked=B.fetches.map(f=>f.method+' '+f.url.split('?')[0]);
  for(const u of ['GET /caps', 'GET /session/resume', 'POST /verse']) assert.ok(asked.includes(u), u);
  assert.deepEqual(B.sockets.map(s=>s.url), ['ws://localhost:5000/ws']);
  assert.deepEqual(window.aron.languages.langs, ['en']);
});

test('Project and Help open their pages', ()=>{
  document.getElementById('project').click();
  document.getElementById('helpBtn').click();
  assert.deepEqual(B.opened.map(a=>a[0]), ['/projector', '/help']);
});

const key=(k,code)=>document.dispatchEvent(new KeyboardEvent('keydown', {key:k, code:code||k, bubbles:true, target:document.body}));
// as a settings snapshot sets it: the switch's own change would also send the setting to the server
const keysOn=on=>{ window.aron.dom.keysBox.checked=on; window.aron.settings.renderKeys(); };
const tips=()=>[document.getElementById('listen').title, window.aron.dom.modeInd.title, document.getElementById('clearWall').title,
                document.getElementById('dlHtml').title].join(' | ');

test('keys: off until Settings turns them on, and no tip names a key that does nothing', ()=>{
  const {mic, listen, dom}=window.aron;
  assert.equal(dom.keysBox.checked, false);
  for(const k of ['2','1','3','h','a','w']) key(k);
  key(' ','Space');
  assert.equal(mic.serviceMode, 'speaking');
  assert.equal(listen.listening, false);
  assert.equal(B.fetches.some(f=>/clear|record|transcript/.test(f.url) && f.method==='POST'), false);
  assert.doesNotMatch(tips(), /\((Space|[123WHA])\)/);
  assert.match(document.getElementById('keysHelp').textContent, /^Off: no key/);
});

test('keys: on, 2 mutes the Mic and 1 unmutes it, and the tips name them', ()=>{
  keysOn(true);
  try{
    key('2'); assert.equal(window.aron.mic.serviceMode, 'singing');
    key('1'); assert.equal(window.aron.mic.serviceMode, 'speaking');
    const t=tips();
    for(const k of ['(Space)','(2)','(W).','(H).']) assert.ok(t.includes(k), k+' in '+t);
    assert.match(document.getElementById('keysHelp').textContent, /^Space start/);
  }finally{ keysOn(false); }
  key('2'); assert.equal(window.aron.mic.serviceMode, 'speaking');
  assert.doesNotMatch(tips(), /\((Space|[123WHA])\)/);
});

test("keys: on, a KVM switch's hotkey does not move the Mic", ()=>{
  keysOn(true);
  try{
    tick(3000);
    for(const lead of ['ScrollLock','Control','Shift','Alt']){      // e.g. Scroll Lock, Scroll Lock, 2
      key(lead); tick(150); key(lead); tick(300); key('2');
      assert.equal(window.aron.mic.serviceMode, 'speaking', lead);
      tick(3000);
    }
    key('2'); assert.equal(window.aron.mic.serviceMode, 'singing');  // the operator's own, alone
    key('1'); assert.equal(window.aron.mic.serviceMode, 'speaking');
  }finally{ keysOn(false); }
});
