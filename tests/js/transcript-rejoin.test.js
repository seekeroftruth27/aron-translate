// A page that comes back while the server is still listening for it takes the service up again
// (transcript.js, engRejoin), and only then.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {J} from '../../app/static/operator/record.js';
import * as listen from '../../app/static/operator/listen.js';
import '../../app/static/operator/transcript.js';

const S='session-2026-11-26_10-00-00';
let seq=0;
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const state=s=>sock().say({type:'transcript.state', seq:++seq, at:1, data:s});
const asked=()=>B.fetches.filter(f=>f.url.startsWith('/session/resume')).length;

before(()=>{
  caps.stt_stream=true;
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
});
beforeEach(()=>{
  if(listen.listening) listen.stop();
  Object.assign(J,{id:undefined, started:null, rows:[]});
  B.fetches.length=0;
  B.answer=url=>url.startsWith('/session/resume') ? {id:S, started:1, rows:[{n:1, seq:1, src:'Una', tgt:'One'}]} : undefined;
});

test('a page that comes back listens on', async()=>{
  state({listening:true, session:S, audio:false}); await settle();
  assert.deepEqual([asked(), J.id, listen.listening], [1, S, true]);
});

test('also once it has taken the record up already', async()=>{
  Object.assign(J,{id:S, started:1});                     // the page takes the record up as it loads
  state({listening:true, session:S, audio:false}); await settle();
  assert.deepEqual([asked(), listen.listening], [0, true]);
});

test('not a session it does not have', async()=>{
  Object.assign(J,{id:'session-2026-11-26_09-00-00', started:1});
  state({listening:true, session:S, audio:false}); await settle();
  assert.equal(listen.listening, false);
});

test('not while another page has the audio', async()=>{
  state({listening:true, session:S, audio:true}); await settle();
  assert.deepEqual([asked(), listen.listening], [0, false]);
});
