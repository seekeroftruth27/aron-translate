// The page's end of the channel (app/static/shared/channel.js): one socket, events once and in
// order, resumed after a drop, commands answered or given up on.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {Channel} from '../../app/static/shared/channel.js';

let timers, socks, got, c;
class WS{ constructor(){ this.sent=[]; socks.push(this); } send(t){ this.sent.push(JSON.parse(t)); } close(){ this.closed=true; } }
const last=()=>socks[socks.length-1];
const say=m=>last().onmessage({data:JSON.stringify(m)});
const up=(epoch='e1',seq=0)=>{ last().onopen(); say({type:'welcome',protocol:1,epoch,seq,role:'operator'}); };
const ev=(seq,d)=>say({type:'status.cost',seq,at:1,data:d});
const fire=ms=>{ const t=timers.find(t=>t.ms===ms); timers=timers.filter(x=>x!==t); t.f(); };
const waits=()=>timers.map(t=>t.ms);
const data=()=>got.filter(g=>g[0]==='status.cost').map(g=>g[1]);

beforeEach(()=>{
  timers=[]; socks=[]; got=[]; let tid=0;
  c=new Channel({url:'ws://x', topics:['status'], client:'p1', WebSocket:WS,
                 setTimeout:(f,ms)=>{ timers.push({id:++tid,f,ms}); return tid; }, clearTimeout:id=>{ timers=timers.filter(t=>t.id!==id); }});
  for(const t of ['status.cost','snapshot:status','state','resync','refused']) c.on(t,d=>got.push([t,d]));
  c.open();
});

test('hello, then live', ()=>{
  up();
  assert.deepEqual([c.state, last().sent[0].type, last().sent[0].since], ['live','hello',null]);
});

test('events once and in order', ()=>{
  up(); ev(1,'a'); ev(2,'b'); ev(2,'b'); ev(1,'a'); ev(4,'c');
  assert.deepEqual(data(), ['a','b','c']);
});

test('it resumes from the last event', ()=>{
  up(); ev(1,'a'); ev(2,'b'); last().onclose(); fire(250); up('e1',5); ev(3,'x'); ev(4,'y');
  assert.deepEqual(last().sent[0].since, {epoch:'e1', seq:2});
  assert.deepEqual(data(), ['a','b','x','y']);
});

test('a restarted server starts the count again', ()=>{
  up('e1',0); ev(900,'old'); last().onclose(); fire(250); up('e2',3);
  say({type:'snapshot',topic:'status',seq:3,data:{cost:'new'}}); ev(4,'z');
  assert.deepEqual(data(), ['old','z']);
  assert.equal(c.seq, 4);
});

test('an event the snapshot holds is not repeated', ()=>{
  up('e1',7); say({type:'snapshot',topic:'status',seq:7,data:{}}); ev(7,'in it'); ev(8,'next');
  assert.deepEqual(data(), ['next']);
});

test('it backs off, and starts again from the shortest wait once back', ()=>{
  const a=[];
  for(let i=0;i<7;i++){ last().onclose(); a.push(timers[timers.length-1].ms); fire(a[i]); }
  assert.deepEqual(a, [250,500,1000,2000,5000,5000,5000]);
  up(); last().onclose();
  assert.ok(waits().includes(250));
});

test('one socket at a time', ()=>{
  up(); last().onerror&&last().onerror(); last().onclose&&last().onclose(); c.open();
  assert.deepEqual([socks.length, waits().filter(x=>x===250).length], [1,1]);
});

test('silence is a dead link, and a ping is answered', ()=>{
  up(); fire(15000);
  assert.deepEqual([c.state, socks[0].closed], ['reconnecting', true]);
  fire(250); up(); say({type:'ping'});
  assert.equal(last().sent[1].type, 'pong');
});

test('commands are answered, refused, or given up on', async()=>{
  const acks=[];
  up();
  const all=[c.cmd('a').then(()=>acks.push('ok')), c.cmd('b').catch(e=>acks.push(e.message)), c.cmd('d').catch(e=>acks.push(e.message))];
  say({type:'ack',cid:'1',ok:true}); say({type:'ack',cid:'2',ok:false,error:'no such thing'}); fire(2000);
  await Promise.all(all);
  assert.deepEqual(acks.sort(), ['no answer','no such thing','ok']);
});

test('a command crosses a reconnect with the same number', ()=>{
  up(); c.cmd('a',{x:1}).catch(()=>{}); last().onclose(); fire(250); up();
  assert.deepEqual([socks[0].sent[1], last().sent[1]].map(m=>[m.cid,m.name,m.args.x]), [['1','a',1],['1','a',1]]);
});

test('an older page is told, and stops', ()=>{
  last().onopen(); say({type:'welcome',protocol:2,refused:'protocol'});
  assert.deepEqual([c.state, waits().filter(x=>x<15000).length, got.filter(g=>g[0]==='refused').length], ['refused',0,1]);
});

test('a full server is tried again', ()=>{
  last().onopen(); say({type:'welcome',protocol:1,refused:'full'});
  assert.deepEqual([c.state, waits().includes(250)], ['reconnecting', true]);
});

test('a handler that throws does not stop the rest', t=>{
  t.mock.method(console, 'error', ()=>{});
  c.on('status.cost',()=>{ throw new Error('x'); }); c.on('status.cost',d=>got.push(['after',d])); up(); ev(1,'a');
  assert.equal(got.filter(g=>g[0]==='after').length, 1);
  assert.equal(console.error.mock.callCount(), 1);
});

test('readings are dropped while the socket is down', ()=>{
  c.sensor('m',{a:1}); up(); c.sensor('m',{a:2});
  assert.deepEqual(last().sent.filter(m=>m.type==='sensor').map(m=>m.data.a), [2]);
});
