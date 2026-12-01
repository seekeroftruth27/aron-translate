// The room's voice: slices go into one MediaSource. When it reports itself full, the slice that
// failed is retried once space is freed; nothing is skipped (player.js, pumpAppend).
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import './browser.js';
import {J} from '../../app/static/operator/record.js';
import * as P from '../../app/static/operator/player.js';

let appended, removed, full, buffered;
beforeEach(()=>{
  appended=[]; removed=[]; full=0; buffered=[[0,40]];
  J.log.length=0;
  Object.assign(P.AU,{q:[], started:true, broken:false, ms:{readyState:'open'},
    el:{currentTime:20, buffered:{get length(){ return buffered.length; }, start:i=>buffered[i][0], end:i=>buffered[i][1]}},
    sb:{updating:false,
        appendBuffer(b){ if(full>0){ full--; const e=new Error('full'); e.name='QuotaExceededError'; throw e; } appended.push(b.id); },
        remove(a,b){ removed.push([a,b]); buffered[0][0]=b; }}});
});
const push=id=>P.AU.q.push({buf:{id,length:100},el:null});

test('a full buffer frees space and retries the same slice', ()=>{
  for(const i of [1,2,3]) push(i);
  full=1;
  P.pumpAppend();                                     // slice 1 bounces: space is freed
  assert.deepEqual(appended, []);
  assert.deepEqual(removed, [[0,15]]);                 // everything up to 5 s behind the playhead
  assert.equal(P.AU.q.length, 3);                      // nothing dropped
  for(let i=0;i<3;i++) P.pumpAppend();                 // each updateend pumps again
  assert.deepEqual(appended, [1,2,3]);
});

test('with nothing to free the slice is let go, and said', ()=>{
  P.AU.el.currentTime=3;                               // the playhead near the start: nothing behind it
  push(1); push(2); full=1; P.pumpAppend();
  assert.equal(P.AU.q.length, 1);                      // slice 1 let go, slice 2 still waiting
  assert.ok(J.log.some(e=>e.msg.includes('voice buffer full')));
  P.pumpAppend();
  assert.deepEqual(appended, [2]);
});
