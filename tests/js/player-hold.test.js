// The clauses voice's moment (app/static/operator/player.js, holdTicket): whether a clip waits,
// how much silence goes in front of it, the pace it reads at, and what is left out.
import {describe, test, beforeEach, afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick} from './browser.js';
import {steadyBox} from '../../app/static/operator/dom.js';
import {caps} from '../../app/static/operator/caps.js';
import {J} from '../../app/static/operator/record.js';
import * as P from '../../app/static/operator/player.js';

const DUE=22000;      // his first word at 10 s + the 12 s Sentence wait
const PIECE='for the love of God is patient,';     // a clip cut at a comma: its sentence goes on
let steady=false;

beforeEach(()=>{
  B.epoch=0;                                  // epochNow() is then the test's own clock
  caps.el_voice_mode='clauses';
  P.resetAudioTickets();
  P.AU.el=null; P.AU.q=[];
  J.log.length=0; J.events.length=0;
  steady=false;
});

/** A clip whose first word he said at 10 s, offered at `now` ms with `queued` s of speech still
 *  ahead of it, the voice last having said `last` and free at `freeAt`. */
function go(now, {queued=0, last='Amen.', freeAt=0, text='He spoke.'}={}){
  B.t=now;
  P.AU.q=queued?[{buf:{length:queued*16000}}]:[];
  P.AUQ.lastText=last; P.AUQ.freeAt=freeAt;
  if(P.AUQ.timer){ clearTimeout(P.AUQ.timer); P.AUQ.timer=0; }
  steadyBox.checked=steady;
  const slot={spokeMs:10000, text, slices:[['AAAA',false]]};
  const held=P.holdTicket(slot);
  return {held, lead:slot.lead||0, drop:!!slot.drop};
}
/** A new sentence that can start `s` seconds after its moment (the voice busy until then). */
const lateBy=(s,text='He spoke.')=>go(DUE+s*1000-2000,{queued:2,text});
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-3, `${a} is not ${b}`);
const logged=t=>J.log.some(e=>e.msg.includes(t));

describe('a finished sentence goes now', ()=>{
  test('well before its moment it goes', ()=>{
    const r=go(15000);                                     // its moment less 4 s is 18 000
    assert.equal(r.held, false); close(r.lead, 0.3);
  });
  test('after the voice has said what it has', ()=>{
    const r=go(12000,{queued:1.5});                         // quiet at 13 500
    assert.equal(r.held, false); close(r.lead, 0.3);
  });
  test('a closing quote after the full stop ends it too', ()=>{
    assert.equal(go(12000,{text:'and He will be gracious to me."'}).held, false);
  });
  test('early it reads at 1x', ()=>{ go(12000); assert.equal(P.clauseRate, 1); });
});

describe('an unfinished piece waits for its moment', ()=>{
  test('well before its moment it waits', ()=>{ assert.equal(go(15000,{text:PIECE}).held, true); });   // its start, 18 000, is 3 s off
  test('up to 4 s early, with silence in front', ()=>{
    const r=go(16600,{text:PIECE});                         // 1.4 s before 18 000
    assert.equal(r.held, false); close(r.lead, 1.4);
  });
  test('after a closing quote the next piece is new', ()=>{
    assert.equal(go(15000,{last:'and He will be gracious to me."', freeAt:15500, text:PIECE}).held, true);
  });
  test('a clip whose words are unknown waits too', ()=>{ assert.equal(go(15000,{text:null}).held, true); });
  test('when late it starts after a sentence gap, not on the last sound', ()=>{
    const r=go(25000,{queued:2, text:PIECE});               // the voice busy until 27 000, 5 s late
    assert.equal(r.held, false); close(r.lead, 0.3);
  });
  test('far behind, the gap narrows but stays', ()=>{
    close(go(30000,{queued:4, text:PIECE}).lead, 0.2);       // quiet at 34 000, 12 s late
  });
});

describe('the rest of a sentence follows on', ()=>{
  const last='beyond a life of obedience,';
  test('while the voice speaks', ()=>{
    const r=go(15000,{queued:1, last, freeAt:16000});
    assert.equal(r.held, false); close(r.lead, 0.08);
  });
  test('within the grace after it falls silent', ()=>{ assert.equal(go(16800,{last, freeAt:15500}).held, false); });
  test('long after, it is new, and waits if unfinished', ()=>{
    assert.equal(go(15000,{last, freeAt:13000, text:PIECE}).held, true);
    assert.equal(go(15000,{last, freeAt:13000}).held, false);
  });
  test('it keeps the pace', ()=>{
    for(let i=0;i<3;i++) lateBy(20);
    const p=P.clauseRate;
    go(DUE+25000,{queued:1, last, freeAt:DUE+26000});
    assert.equal(P.clauseRate, p);
  });
});

describe('1.1x soon, 1.2x by 18 s behind', ()=>{
  // 1.1x is a soft limit, 1.2x the hard one (2026-12-07). The server also says a long clip shorter
  // past 6 s behind and leaves out what matters little past 12 s (scripts/voice_shorten.py).
  const pace=late=>{ assert.equal(lateBy(late).held, false); return P.clauseRate; };
  const run=(late,n)=>{ let p; for(let i=0;i<n;i++) p=pace(late); return p; };
  test('on time and a little late it reads at 1x', ()=>{ for(const late of [0,3,5]) assert.equal(pace(late), 1); });
  test('past 6 s a little faster, 0.02 a sentence', ()=>{ assert.equal(pace(9), 1.02); assert.equal(pace(9), 1.04); });
  test('1.1x by 10 s, and held there up to 12 s', ()=>{ assert.equal(run(11,10), 1.1); assert.equal(run(12,5), 1.1); });
  test('past 12 s toward 1.2x, reached by 18 s, never past it', ()=>{ assert.equal(run(15,4), 1.08); assert.equal(run(20,12), 1.2); });
  test('back to 1.1x once under 12 s, a step a sentence', ()=>{
    run(20,12); assert.equal(pace(10), 1.18); assert.equal(run(10,8), 1.1);
  });
  test('it holds 1.1x until under 3 s behind, then eases back', ()=>{
    run(11,10); assert.equal(pace(4), 1.1); assert.equal(pace(2), 1.08); assert.equal(pace(1), 1.06);
  });
});

describe('the new pace starts with its sentence', ()=>{
  // schedulePace: a sentence's pace takes effect where it starts, once what is queued ahead of it
  // has been heard. On 2026-11-29 each sentence queued behind it put it off, so while he kept
  // talking the voice never sped up: 20 sentences left out, none faster than 1x.
  let end;
  beforeEach(()=>{ end=0; P.AU.el={currentTime:0, playbackRate:1, buffered:{length:1, start:()=>0, end:()=>end}}; });
  afterEach(()=>{ P.resetAudioTickets(); tick(500); });     // back to 1x for the tests after
  test('the next sentence queued does not put it off', ()=>{
    end=5; P.schedulePace(1.1);                    // 5 s of speech ahead of it
    end=9; P.schedulePace(1.1);                    // the next sentence, 4 s further on
    P.AU.el.currentTime=5; tick(5100);             // the voice reaches the first
    assert.equal(P.clauseRate, 1.1); assert.equal(P.AU.el.playbackRate, 1.1);
  });
  test('each in its turn', ()=>{
    end=5; P.schedulePace(1.1);
    end=9; P.schedulePace(1.04);
    P.AU.el.currentTime=5; tick(5100); assert.equal(P.clauseRate, 1.1);
    P.AU.el.currentTime=9; tick(4000); assert.equal(P.clauseRate, 1.04);
  });
  test('nothing ahead: at once', ()=>{ end=0; P.schedulePace(1.1); assert.equal(P.clauseRate, 1.1); });
});

describe('left out whole, never halved', ()=>{
  test('a sentence 30 s late is left out', ()=>{
    assert.equal(lateBy(31).drop, true);
    assert.ok(logged('left out a sentence, 31 s behind him'));
    assert.deepEqual(J.events.map(e=>[e.kind,e.behind]), [['voice_drop',31.2]]);
  });
  test('and the rest of it too', ()=>{
    assert.equal(lateBy(31,'for we are His workmanship,').drop, true);
    assert.equal(P.natDropping, true);
    assert.equal(go(DUE,{text:'created for good works.'}).drop, true);     // whatever its time
    assert.equal(P.natDropping, false);
    assert.equal(go(16600).drop, false);                                    // the next sentence plays
  });
  test('a clip with no words ends the run', ()=>{ lateBy(31,null); assert.equal(P.natDropping, false); });
  test('a piece carrying on waits until 40 s', ()=>{
    const last='beyond a life of obedience,';
    assert.equal(go(DUE+33000,{queued:1, freeAt:DUE+34000, last}).drop, false);
    assert.equal(go(DUE+40000,{queued:1, freeAt:DUE+41000, last}).drop, true);
  });
});

describe('Steady delay', ()=>{
  // On: every sentence starts at its moment (his first word + the Sentence wait), never sooner,
  // finished or not; a piece carrying on the sentence just spoken still follows straight on.
  beforeEach(()=>{ steady=true; });
  test('a finished sentence waits for its moment', ()=>{ assert.equal(go(15000).held, true); });   // 7 s before 22 000
  test('it starts at its moment, with silence in front', ()=>{
    const r=go(DUE-1200);
    assert.equal(r.held, false); close(r.lead, 1.2);
  });
  test('no 4 s early start for a piece', ()=>{ assert.equal(go(16600,{text:PIECE}).held, true); });   // off, it went 1.4 s ahead of 18 000
  test('a piece carrying on the sentence follows straight on', ()=>{
    const r=go(15000,{last:'and so,', freeAt:14500, text:PIECE});
    assert.equal(r.held, false); close(r.lead, 0.08);
  });
  test('late, it goes after a sentence gap, as before', ()=>{
    const r=lateBy(5);
    assert.equal(r.held, false); close(r.lead, 0.3);
  });
});

describe('Sentence wait', ()=>{
  // Settings › Voice › Sentence wait: how far behind him the voice sits, never under 8 s while
  // the Expression director styles the clips.
  const delayEl=document.getElementById('voiceDelay'), tags=document.getElementById('exprTags');
  beforeEach(()=>{ Object.assign(caps,{voice_delay_s:12, voice_style_s:0, voice_director:'claude'}); delete delayEl.dataset.saved; tags.checked=false; });
  test("the server's delay until the slider is moved", ()=>{ assert.equal(P.voiceDelayS(), 12); });
  test('the slider', ()=>{ delayEl.value='7'; delayEl.dataset.saved='1'; assert.equal(P.voiceDelayS(), 7); });
  test('Expression tags wait at least 8 s', ()=>{
    delayEl.dataset.saved='1'; tags.checked=true;
    delayEl.value='6'; assert.equal(P.voiceDelayS(), 8);
    delayEl.value='10'; assert.equal(P.voiceDelayS(), 10);
  });
});
