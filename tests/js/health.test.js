// The health light beside the name (app/static/operator/health.js): what the server says is wrong
// (aron/health.py) and what only the page can see, the worst first, with what to do on a click.
import {test, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import './browser.js';
import * as H from '../../app/static/operator/health.js';

const $=id=>document.getElementById(id);
const pill=()=>$('healthPill').hidden?'hidden':[$('healthPill').className, $('healthTxt').textContent, $('healthN').textContent];
const INPUT={key:'input', level:'error', text:'No sound is coming in', hint:'The feed into this computer is silent.', since:Date.now()};
const QUIET={key:'quiet', level:'warn', text:'Listening, but nothing captioned for 25 min', hint:'Press Stop.', since:Date.now()-60000};

beforeEach(()=>{ H.takeHealth({issues:[]}); for(const k of ['mic','link','voice.play']) H.clearLocal(k); });

test('nothing wrong, no light; then the worst first', ()=>{
  assert.equal(pill(), 'hidden');
  H.takeHealth({issues:[QUIET]});
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 25 min', '']);
  H.takeHealth({issues:[QUIET, INPUT]});
  assert.deepEqual(pill(), ['health error', 'No sound is coming in', '+1']);
  assert.equal($('healthDot').className, 'dot error');
});

test("the page's own, beside the server's", ()=>{
  H.takeHealth({issues:[QUIET]});
  H.localIssue('link','error','Lost the link to the Áron server','Start Áron again.');
  assert.deepEqual(pill(), ['health error', 'Lost the link to the Áron server', '+1']);
  const since=H.issues()[0].since;
  H.localIssue('link','error','Lost the link to the Áron server','Start Áron again.');
  assert.equal(H.issues()[0].since, since);                                   // the same, still: when it began
  H.clearLocal('link');
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 25 min', '']);
  H.takeHealth({issues:[]});
  assert.equal(pill(), 'hidden');
});

test('a click lists each with what to do, and Escape closes it', ()=>{
  H.takeHealth({issues:[INPUT, QUIET]});
  $('healthPill').click();
  assert.equal($('healthPanel').hidden, false);
  const rows=$('healthPanel').querySelectorAll('.hi');
  assert.equal(rows.length, 2);
  assert.equal(rows[0].querySelector('.hit').textContent, 'No sound is coming in');
  assert.equal(rows[0].querySelector('.hih').textContent, 'The feed into this computer is silent.');
  assert.match(rows[1].querySelector('.his').textContent, /^Worth a look · for 1 min/);
  document.dispatchEvent(Object.assign(new KeyboardEvent('keydown'), {key:'Escape'}));
  assert.equal($('healthPanel').hidden, true);
});

test('Dismiss: off the light until it changes, or clears and comes back', ()=>{
  H.takeHealth({issues:[QUIET, INPUT]});
  $('healthPill').click();
  $('healthPanel').querySelectorAll('.hid')[0].click();                       // No sound is coming in
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 25 min', '']);
  assert.equal($('healthPanel').querySelectorAll('.hi').length, 1);
  H.takeHealth({issues:[{...QUIET, text:'Listening, but nothing captioned for 26 min'}, INPUT]});
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 26 min', '']);   // still dismissed
  $('healthPanel').querySelectorAll('.hid')[0].click();                       // and the other
  assert.equal(pill(), 'hidden');
  assert.equal($('healthPanel').hidden, true);
  H.takeHealth({issues:[{...INPUT, level:'warn'}]});                           // it changed: shown again
  assert.deepEqual(pill(), ['health warn', 'No sound is coming in', '']);
  H.takeHealth({issues:[]});
  H.takeHealth({issues:[{...QUIET, since:Date.now()}]});                       // cleared, and back: shown again
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 25 min', '']);
  H.localIssue('voice.play','error','The voice cannot play: blocked','Click anywhere on the page.');
  $('healthPill').click();
  $('healthPanel').querySelectorAll('.hid')[0].click();                       // the page's own, too
  assert.deepEqual(pill(), ['health warn', 'Listening, but nothing captioned for 25 min', '']);
  document.dispatchEvent(Object.assign(new KeyboardEvent('keydown'), {key:'Escape'}));
});

test('another Áron listening, for the Start button to ask about', ()=>{
  assert.equal(H.otherListening(), '');
  H.takeInstances({pages:1, others:[{where:'on this computer (port 5001)', listening:true, version:'3.0.1'},
                                     {where:'on JOHN-LAPTOP (192.168.1.20)', listening:false, version:'3.0.0'}]});
  assert.equal(H.otherListening(), 'Another Áron is listening on this computer (port 5001)');
  H.takeInstances({pages:1, others:[]});
});
