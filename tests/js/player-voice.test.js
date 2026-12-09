// The page's end of the voice on the channel (player.js): each spoken caption's audio comes as
// voice.audio slices and ends with voice.done, on the ticket its caption took; a slice missed
// leaves out the rest of that caption only, and nothing waits for ever.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B} from './browser.js';
import {caps} from '../../app/static/operator/caps.js';
import {chan} from '../../app/static/operator/chan.js';
import {J} from '../../app/static/operator/record.js';
import * as P from '../../app/static/operator/player.js';

let seq=0, capN=0, ended;
const sock=()=>B.sockets[B.sockets.length-1];
const say=(type,data)=>sock().say({type, seq:++seq, at:1, data});
before(()=>{ chan.open(); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'}); });
beforeEach(()=>{
  caps.el_voice_mode='';                       // a caption at a time: its slices go straight on
  Object.assign(P.AU,{el:null,ms:null,sb:null,q:[],started:false,broken:false,clipStart:true,tail:false,frame:null});
  sock().say({type:'snapshot',topic:'voice',seq:++seq,data:{open:[]}});     // what an earlier test left open ends
  P.resetAudioTickets(); ended=[]; J.log.length=0;
});
/** A caption's voice, on a ticket of its own. */
function open(){ const t=P.openAudioTicket(null,0), cap='p.'+(++capN); P.capOpen(cap,t,(clips,err)=>ended.push([t,clips.length,err])); return [cap,t]; }
const au=(cap,i,text,last=false)=>say('voice.audio',{cap,i,data:Buffer.from(text).toString('base64'),last,text:i===0?'t':null});
const played=()=>P.AU.q.map(x=>Buffer.from(x.buf).toString());
const closed=t=>!P.AUQ.held.has(t) && P.AUQ.serving>t;
const capTimers=()=>B.timers.filter(t=>t.every==null && Math.round(t.at-B.t)===75000);

test('audio, then done', ()=>{
  const [c,t]=open(); au(c,0,'A'); au(c,1,'B',true); say('voice.done',{cap:c});
  assert.deepEqual(played(), ['A','B']);
  assert.ok(closed(t));
  assert.deepEqual(ended, [[t,1,'']]);          // one clip kept for Replay
});

test('a caption the server left out ends unspoken, and the log and record say why', ()=>{
  const [c,t]=open(); J.events.length=0;
  say('voice.done',{cap:c, spoke:false, notes:[{chars:17, behind:14.2, imp:0.9, left:true}]});
  assert.deepEqual(played(), []);
  assert.ok(closed(t));
  assert.deepEqual(ended, [[t,0,'']]);
  assert.ok(J.log.some(e=>e.msg.includes('left out a sentence that mattered little, 14 s behind')));
  assert.deepEqual(J.events.map(e=>[e.kind,e.behind,e.imp]), [['voice_left',14.2,0.9]]);
});

test("a clip's note that is not a left-out says nothing in the log", ()=>{
  const [c]=open(); J.events.length=0;
  au(c,0,'A',true); say('voice.done',{cap:c, spoke:true, notes:[{chars:90, behind:8, imp:2.1, now:50, said:'Shorter.'}]});
  assert.equal(J.log.some(e=>e.msg.includes('left out')), false);
  assert.deepEqual(J.events, []);
});

test('a missed slice leaves out the rest of that caption only', ()=>{
  const [a,ta]=open(), [b,tb]=open();
  au(a,0,'A'); au(a,2,'C'); au(a,3,'D'); au(b,0,'X',true);
  say('voice.done',{cap:a}); say('voice.done',{cap:b});
  assert.deepEqual(played(), ['A','X']);
  assert.ok(closed(ta) && closed(tb));
});

test('one never answered does not hold the rest', ()=>{
  const [a,ta]=open(), [b,tb]=open();
  au(b,0,'X',true); say('voice.done',{cap:b});
  assert.deepEqual(played(), []);                // behind a's ticket
  const t=capTimers().find(x=>x); B.timers=B.timers.filter(x=>x!==t); t.fn();     // 75 s, nothing from a
  assert.deepEqual(played(), ['X']);
  assert.ok(closed(ta) && closed(tb));
  assert.ok(J.log.some(e=>e.msg.includes('no answer for a caption')));
});

test('audio keeps a caption waiting', ()=>{
  const [a]=open(); const first=capTimers().map(t=>t.id);
  au(a,0,'A');
  const now=capTimers().map(t=>t.id);
  assert.equal(now.length, 1);
  assert.notDeepEqual(now, first);               // waited for again, from now
});

test('a restarted server: what it no longer has will not come', ()=>{
  const [a,ta]=open(), [b,tb]=open(), [c,tc]=open();
  sock().say({type:'snapshot',topic:'voice',seq:++seq,data:{open:[b]}});
  assert.deepEqual(ended.map(e=>e[0]), [ta,tc]);
  assert.ok(!closed(tb));
});

test("another page's captions are ignored", ()=>{
  au('q.1',0,'A'); say('voice.done',{cap:'q.1'});
  assert.deepEqual([played(), ended], [[], []]);
});

test('ended once', ()=>{
  const [a,ta]=open(); say('voice.done',{cap:a, err:'quota'}); say('voice.done',{cap:a});
  assert.deepEqual(ended, [[ta,0,'quota']]);
});

test('audio from before Stop never lands in the next session', ()=>{
  const old=P.openAudioTicket(null,0); P.resetAudioTickets(); const now=P.openAudioTicket(null,0);
  P.audioSlice(old,Buffer.from('OLD').toString('base64'),true,'x'); P.closeAudioTicket(old);
  P.audioSlice(now,Buffer.from('NEW').toString('base64'),true,'y');
  assert.deepEqual(played(), ['NEW']);
});
