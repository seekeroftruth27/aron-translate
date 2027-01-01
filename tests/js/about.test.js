// About this service (about.js): the box behind the first button at the top right. It is saved as it closes,
// whatever closes it; another window's words do not take the place of what is being typed; and the button
// is lit, and says what is in it, while there is something.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {B, settle, ROOT} from './browser.js';

const $=id=>document.getElementById(id), btn=$('aboutBtn'), panel=$('aboutPanel'), box=$('aboutText');
const VIGIL='A vigil for Mary Novak\nMusicians: Ruth, Caleb';
const press=(el,type='pointerdown')=>el.dispatchEvent(new Event(type,{bubbles:true}));
const type=text=>{ box.value=text; box.dispatchEvent(new Event('input',{bubbles:true})); };
let A, S, chan, sock;
/** What the page has asked the server to keep, and the server says yes. */
const sent=async()=>{ await settle(); const out=[];
  for(const m of sock.sent.splice(0).map(x=>JSON.parse(x)).filter(m=>m.name==='settings.set')){
    out.push(m.args.changes); sock.say({type:'settings.changed',seq:++seq,data:{changes:m.args.changes}}); sock.say({type:'ack',cid:m.cid,ok:true}); }
  await settle(); return out; };
let seq=10;
before(async()=>{
  A=await import('../../app/static/operator/about.js'); S=await import('../../app/static/operator/settings.js');
  ({chan}=await import('../../app/static/operator/chan.js'));
  chan.open(); sock=B.sockets.at(-1); sock.up();
  sock.say({type:'welcome',epoch:'e',seq,role:'operator'});
  S.takeSettings({values:{langs:'en',about:''},menu:{max_targets:5,models:[],voices:[]},plan:{}});
  S.settingsSettled(); await sent();
});
beforeEach(async()=>{ if(!panel.hidden){ type(A.about); $('aboutDone').click(); } S.takeSettings({values:{langs:'en',about:''},menu:S.menu,plan:{}}); await sent(); });

test('it stands first among the buttons at the top right, and takes 500 characters as the server does', ()=>{
  assert.equal(btn.parentNode.children[0], btn);
  assert.ok(btn.parentNode.classList.contains('utils'));
  const py=fs.readFileSync(path.join(ROOT,'aron','settings.py'),'utf8'), note=fs.readFileSync(path.join(ROOT,'scripts','about_note.py'),'utf8');
  assert.deepEqual([+box.getAttribute('maxlength'),+/^ABOUT_MAX = (\d+)/m.exec(py)[1],+/^LIMIT = (\d+)/m.exec(note)[1]], [500,500,500]);
});

test('Done saves what was typed, once, and the button is lit and tells it', async()=>{
  assert.deepEqual([btn.classList.contains('on'),btn.title,panel.hidden], [false,'About this service: fewer misheard names',true]);
  btn.click();
  assert.deepEqual([panel.hidden,btn.getAttribute('aria-expanded'),document.activeElement,$('aboutN').textContent], [false,'true',box,'0 / 500']);
  type(VIGIL); assert.equal($('aboutN').textContent, VIGIL.length+' / 500');
  assert.deepEqual(await sent(), []);                      // not while it is typed: each change opens Soniox's stream anew
  $('aboutDone').click();
  assert.deepEqual([await sent(),A.about,panel.hidden,btn.getAttribute('aria-expanded'),document.activeElement], [[{about:VIGIL}],VIGIL,true,'false',document.body]);
  assert.deepEqual([btn.classList.contains('on'),btn.title], [true,'About this service:\n'+VIGIL]);
  btn.click(); assert.equal(box.value,VIGIL); $('aboutDone').click();
  assert.deepEqual(await sent(), []);                      // nothing changed: nothing said
});

test('whatever closes it saves it: Esc, its button, a press or a step to anything else', async()=>{
  const by={esc:()=>box.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true})), button:()=>{ press(btn); btn.click(); },
            press:()=>press($('listen')), tab:()=>press($('listen'),'focusin')};
  for(const [how,go] of Object.entries(by)){
    btn.click(); type(how); press(box); press(panel,'focusin'); assert.equal(panel.hidden,false,how+': a press inside leaves it open');
    go(); assert.deepEqual([panel.hidden,await sent()], [true,[{about:how}]], how);
  }
});

test('Start, pressed while it is open, finds the note saved', async()=>{
  btn.click(); type(VIGIL);
  let had=null; const start=()=>{ had=A.about; };
  $('listen').addEventListener('click',start); press($('listen')); $('listen').click(); $('listen').removeEventListener('click',start);
  assert.equal(had,VIGIL); await sent();
});

test('emptied, it is nothing again', async()=>{
  btn.click(); type(VIGIL); $('aboutDone').click(); await sent();
  btn.click(); type('  \n '); $('aboutDone').click();
  assert.deepEqual([await sent(),btn.classList.contains('on'),btn.title], [[{about:''}],false,'About this service: fewer misheard names']);
});

test('another window\'s words come in, and never over what is being typed here', async()=>{
  const other=text=>{ sock.say({type:'settings.changed',seq:++seq,data:{changes:{about:text}}}); };
  other('From the other window'); assert.deepEqual([A.about,btn.classList.contains('on')], ['From the other window',true]);
  btn.click(); other('Again'); assert.equal(box.value,'Again');                 // open, and nothing typed yet
  type('Mine'); other('Third'); assert.deepEqual([box.value,A.about], ['Mine','Third']);
  $('aboutDone').click(); assert.deepEqual(await sent(), [{about:'Mine'}]);
  btn.click(); other('Fourth'); $('aboutDone').click();
  assert.deepEqual([await sent(),A.about], [[],'Fourth']);                      // nothing typed: theirs stays
});

test('the server\'s tidier text is what the box shows from then on', async()=>{
  btn.click(); type('One\t two'); $('aboutDone').click(); await settle();
  const m=sock.sent.splice(0).map(x=>JSON.parse(x)).find(m=>m.name==='settings.set');
  sock.say({type:'settings.changed',seq:++seq,data:{changes:{about:'One  two'}}}); sock.say({type:'ack',cid:m.cid,ok:true}); await settle();
  assert.equal(A.about,'One  two'); assert.deepEqual(await sent(), []);
  btn.click(); assert.equal(box.value,'One  two'); $('aboutDone').click();
});

test('at the limit the count says so', ()=>{
  btn.click(); type('x'.repeat(500)); assert.deepEqual([$('aboutN').textContent,$('aboutN').classList.contains('full')], ['500 / 500',true]);
  type('x'); assert.equal($('aboutN').classList.contains('full'),false); type(''); $('aboutDone').click();
});
