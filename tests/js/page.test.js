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

test('keys: 2 mutes the Mic, 1 unmutes it', ()=>{
  const key=k=>document.dispatchEvent(new KeyboardEvent('keydown', {key:k, bubbles:true, target:document.body}));
  key('2'); assert.equal(window.aron.mic.serviceMode, 'singing');
  key('1'); assert.equal(window.aron.mic.serviceMode, 'speaking');
});
