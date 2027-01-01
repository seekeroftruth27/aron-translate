// A page that comes back while the server is still listening for it takes the service up again
// (transcript.js, engRejoin), and only then: the window that had it at once, the only one there is
// after a moment, and any other once the one that had it has had the time to come back.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, settle, tick} from './browser.js';
import {chan} from '../../app/static/operator/chan.js';
import {caps} from '../../app/static/operator/caps.js';
import {takeInstances} from '../../app/static/operator/health.js';
import {J} from '../../app/static/operator/record.js';
import * as listen from '../../app/static/operator/listen.js';
import '../../app/static/operator/transcript.js';

let S='', n=0, seq=0;
const sock=()=>B.sockets.find(s=>s.url.endsWith('/ws'));
const state=s=>sock().say({type:'transcript.state', seq:++seq, at:1, data:s});
const asked=()=>B.fetches.filter(f=>f.url.startsWith('/session/resume')).length;
/** Time goes by in steps, with what the page awaits coming in between them, and the server there. */
const pass=async ms=>{ await settle(); for(;ms>0;ms-=500){ tick(Math.min(ms,500)); sock().say({type:'ping'}); await settle(); } };

before(()=>{
  caps.stt_stream=true;
  chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
});
beforeEach(()=>{
  if(listen.listening) listen.stop();
  S='session-2026-11-26_10-00-'+String(++n).padStart(2,'0');      // one stopped here is not taken up again
  Object.assign(J,{id:undefined, started:null, rows:[]});
  takeInstances({pages:1,others:[]});
  B.fetches.length=0;
  B.answer=url=>url.startsWith('/session/resume') ? {id:S, started:1, rows:[{n:1, seq:1, src:'Una', tgt:'One'}]} : undefined;
});

test('a page that comes back listens on, once the server has counted it in', async()=>{
  state({listening:true, session:S, audio:false}); await pass(400);
  assert.equal(listen.listening, false);
  await pass(100);
  assert.deepEqual([asked(), J.id, listen.listening], [1, S, true]);
});

test('also once it has taken the record up already', async()=>{
  Object.assign(J,{id:S, started:1});                     // the page takes the record up as it loads
  state({listening:true, session:S, audio:false}); await pass(500);
  assert.deepEqual([asked(), listen.listening], [0, true]);
});

test('not a session it does not have', async()=>{
  Object.assign(J,{id:'session-2026-11-26_09-00-00', started:1});
  state({listening:true, session:S, audio:false}); await pass(500);
  assert.equal(listen.listening, false);
});

test('not while another page has the audio', async()=>{
  state({listening:true, session:S, audio:true}); await pass(500);
  assert.deepEqual([asked(), listen.listening], [0, false]);
});

test('with another window open it waits, and that one may come back', async()=>{
  takeInstances({pages:2,others:[]});
  state({listening:true, session:S, audio:false}); await pass(3000);
  state({listening:true, session:S, audio:true}); await pass(6000);
  assert.equal(listen.listening, false);
});

test('and one that has been open a while goes on with it if nobody does', async()=>{
  await pass(10000);
  state({listening:true, session:S, audio:false}); await pass(7900);
  assert.equal(listen.listening, false);
  await pass(100);
  assert.deepEqual([J.id, listen.listening], [S, true]);
});

test('not one that was stopped here while the link was down', async()=>{
  Object.assign(J,{id:S, started:1});
  await listen.start(); listen.stop();
  state({listening:true, session:S, audio:false}); await pass(20000);
  assert.equal(listen.listening, false);
  state({listening:true, session:'session-2026-11-26_12-00-00', audio:false});            // the next one may be
  J.id='session-2026-11-26_12-00-00'; await pass(8000);
  assert.equal(listen.listening, true);
});

test('a window loaded again in the middle of its service goes on at once', async()=>{
  const mark=()=>sessionStorage.getItem('ct_listening');
  await listen.start(); assert.equal(mark(), '1');
  listen.stop(); assert.equal(mark(), null);
  B.t=0;                                                  // the page is loaded: its clock begins again
  for(const [had,waits] of [['1',false],['0',true]]){
    sessionStorage.setItem('ct_listening',had);
    const {myTurn}=await import('../../app/static/shared/capture.js?had='+had);
    let turn=false; myTurn().then(()=>{ turn=true; }); await settle();
    assert.equal(turn, !waits);
  }
});
