// Where each language goes (app/static/operator/places.js): the tables in Settings, and what its tag says of it.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, device, plugged, settle, tick} from './browser.js';
import {ttsBox} from '../../app/static/operator/dom.js';
import {caps, LANG_NAMES} from '../../app/static/operator/caps.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import * as P from '../../app/static/operator/places.js';
import * as S from '../../app/static/operator/settings.js';
import {issues} from '../../app/static/operator/health.js';
import {takePipe} from '../../app/static/operator/lights.js';
import {chan} from '../../app/static/operator/chan.js';

const $=id=>document.getElementById(id), ws=()=>B.sockets.at(-1);
const OUTS=[device('output','default','Default - Speakers (Realtek)'), device('output','communications','Communications - Speakers (Realtek)'),
            device('output','a1','Speakers (Realtek)'), device('output','u1','Line 1/2 (USB Audio)'), device('output','u2','Line 3/4 (USB Audio)')];
const PLAN={voice:{languages:['en','ro','es']},models:['m'],targets:['en','ro','es','uk'],router_available:true};
/** The server's answer: these settings, and what it makes of them. */
function told(values={},plan={}){
  const v={langs:'en,ro,es',projectors:{0:['en','ro']},speakers:{en:'',ro:''},webText:[],webSpeech:[],webAsked:[],tts:true,...values};
  S.takeSettings({values:v,menu:{models:[{id:'m',label:'m',provider:'x'}],voices:[],max_targets:5,windows:5},plan:{...PLAN,
    out:{web:!!v.webText.length,text:v.webText,speech:v.webSpeech},room:{screens:v.projectors,speakers:v.speakers},...plan}});
}
const cells=id=>$(id).querySelector('tbody').children.map(tr=>tr.children.map(td=>{
  const x=td.querySelector('select')||td.firstChild; return td.localName==='th' ? td.textContent : x.type==='checkbox' ? (x.checked ? 'on' : x.disabled ? 'no' : 'off') : x.selectedOptions[0].textContent; }));
const head=id=>$(id).querySelector('thead').firstChild.children.map(th=>th.textContent);
const at=(id,k)=>$(id).querySelectorAll('[data-at]').find(x=>x.getAttribute('data-at')===k);
/** What the page sends, answered as the server does: what it made of it, then that it has. */
const sent=()=>{
  for(const m of ws().sent.splice(0).map(x=>JSON.parse(x)).filter(m=>m.type==='cmd')){
    const c=last=m.args.changes, v={...S.setSrv,...c};
    ws().say({type:'settings.changed',seq:++seq,at:1,data:{changes:c,plan:{...S.plan,out:{web:!!v.webText.length,text:v.webText,speech:v.webSpeech},room:{screens:v.projectors,speakers:v.speakers}}}});
    ws().say({type:'ack',cid:m.cid,ok:true});
  }
  return last;
};
const go=async()=>{ await settle(); const x=sent(); await settle(); last=null; return x; };
let last=null, seq=0;
const listening=on=>ws().say({type:'transcript.state',seq:++seq,at:1,data:{listening:on,session:'s',client:'other',audio:true,direction:'',bands:null,voices:[]}});

before(async()=>{
  Object.assign(caps,{target_languages:['en','ro','es','uk'],heard_languages:['en','ro','es','uk'],tts:true,publish:true,port:5000,initial_settings:{values:{langs:'en'}}});
  Object.assign(LANG_NAMES,{en:'English',ro:'Romanian',es:'Spanish',uk:'Ukrainian'});
  chan.open(); ws().up(); ws().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
  told(); L.buildLangMenus(); await plugged(OUTS); S.settingsSettled(); await go();
});
beforeEach(async()=>{ listening(false); Object.assign(caps,{publish:true,propresenter:false,youtube:false,lan_url:''}); takePipe({projectors:0,screens:{},web:null}); await plugged(OUTS); told(); await go(); });

// Its rows: the port, the languages there, + where there is room for another, and 'bin' where it can be removed.
const wall=()=>$('wallTable').querySelector('tbody').children.map(tr=>[tr.firstChild.textContent, ...tr.querySelectorAll('.lang').map(x=>x.textContent||'+'), ...(tr.querySelector('.bin') ? ['bin'] : [])].join(' '));
const offered=()=>{ const m=$('wallTable').querySelectorAll('.menu'); return m.length ? m[0].children.map(o=>o.textContent) : null; };
const esc=()=>document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
test('a row for each projector: its port, and the languages that it shows', async()=>{
  assert.deepEqual([head('wallTable'), wall()], [['Port','Languages',''], ['5000 EN RO','5001']]);      // two at most, so no +
  assert.deepEqual([$('wallHelp').textContent, $('wallWhere').textContent], ['Two take turns: the one not being spoken shows','Other computers need CT_LAN=1 in .env']);
  assert.equal(at('wallTable','ro0').title, 'Take Romanian off projector 5000');
  at('wallTable','ro0').focus(); at('wallTable','ro0').click();
  assert.deepEqual([wall()[0], document.activeElement.title, (await go()).projectors], ['5000 EN +', 'Add a language to projector 5000', {0:['en']}]);
  told({projectors:{0:['en']}}); assert.equal($('wallHelp').textContent, '');
});

test('+ lists the languages that are not on it, and a pick puts one there', async()=>{
  told({projectors:{0:['en']}}); const plus=()=>at('wallTable','+0');
  assert.deepEqual([offered(), plus().getAttribute('aria-expanded')], [null,'false']);
  plus().click(); assert.deepEqual([offered(), plus().getAttribute('aria-expanded')], [['RomanianRO','SpanishES'],'true']);
  takePipe({projectors:1,screens:{0:1},web:null}); P.renderPlaces(); assert.ok(offered());         // its window opens: the menu stays
  at('wallTable','es0').click();
  assert.deepEqual([wall()[0], offered(), (await go()).projectors], ['5000 EN ES', null, {0:['en','es']}]);
  told({projectors:{0:['en']}}); plus().click(); plus().click(); assert.equal(offered(), null);    // the same + closes it,
  plus().click(); $('wallHelp').click(); assert.equal(offered(), null);                            // a click elsewhere,
  $('setBtn').click(); plus().focus(); plus().click(); esc();                                      // and Esc: the menu, not Settings with it
  assert.deepEqual([offered(), $('settings').hidden, document.activeElement===plus()], [null,false,true]);
  esc(); assert.equal($('settings').hidden, true);
  told({langs:'en',projectors:{0:['en']}}); assert.equal(wall()[0], '5000 EN');                    // no other language: no +
});

test('the last row adds the next port, with a language that no projector has yet; a bin takes one away', async()=>{
  const add=()=>$('wallTable').querySelector('.port.add');
  assert.equal(add().title, 'Add a projector at port 5001'); add().click();
  assert.deepEqual([wall(), offered(), (await go()).projectors], [['5000 EN RO','5001 ES + bin','5002'], null, {0:['en','ro'],1:['es']}]);
  told({projectors:{0:['en','ro'],1:['es']}}); add().click();                                      // every language has one: it asks for its own
  assert.deepEqual([wall().slice(2), offered(), (await go()).projectors], [['5002 + bin','5003'], ['EnglishEN','RomanianRO','SpanishES'], {0:['en','ro'],1:['es'],2:[]}]);
  Object.assign(caps,{lan_url:'http://192.168.1.20:5000'}); told({projectors:{0:['en','ro'],1:['es'],3:[]}});
  assert.equal($('wallWhere').textContent, 'On other computers: 192.168.1.20:5000, 192.168.1.20:5001, 192.168.1.20:5003');
  const x=$('wallTable').querySelectorAll('.bin');
  assert.deepEqual(x.map(b=>b.title), ['Remove projector 5001','Remove projector 5003']);          // the first one stays
  x[0].click();
  assert.deepEqual((await go()).projectors, {0:['en','ro'],3:[]});
  told({projectors:{0:[],1:[],2:[],3:[],4:[]}}); assert.deepEqual([wall().length, add()], [5,null]);        // five, and no other
});

test('ProPresenter is a row of its own, where it is set up and does not follow the Mic', ()=>{
  Object.assign(caps,{propresenter:true}); told({projectors:{0:['en'],pp:['ro']}});
  assert.deepEqual(wall(), ['5000 EN +','ProPresenter RO +','5001']);
  Object.assign(caps,{propresenter_follow_mic:true}); told({projectors:{0:['ro'],pp:['ro']}}); assert.deepEqual(wall(), ['5000 RO +','5001']);
  delete caps.propresenter_follow_mic;
});

test('Project opens the one projector, or asks which', ()=>{
  B.opened.length=0; $('project').click();
  assert.deepEqual([B.opened.map(o=>o.slice(0,2)), $('projMenu').hidden], [[['/projector','aronProjector']], true]);
  told({projectors:{0:['en','ro'],1:['es'],2:[]}}); $('project').click();
  const rows=()=>$('projMenu').children;
  assert.deepEqual([$('projMenu').hidden, rows().map(b=>b.textContent)], [false, ['5000English and Romanian','5001Spanish','5002no language']]);
  rows()[1].click();
  assert.deepEqual([B.opened.at(-1).slice(0,2), $('projMenu').hidden], [['http://localhost:5001/','aronProjector1'], true]);
});

test('online: text and speech, language by language', async()=>{
  assert.deepEqual([head('webTable'), cells('webTable')], [['','Text','Speech'], [['English','off','off'],['Romanian','off','off'],['Spanish','off','off']]]);
  at('webTable','esspeech').click();                                                   // a phone hears what it reads
  const x=await go(); assert.deepEqual([x.webText,x.webSpeech,cells('webTable')[2]], [['es'],['es'],['Spanish','on','on']]);
  at('webTable','estext').click();
  assert.deepEqual([(await go()).webText, cells('webTable')[2]], [[], ['Spanish','off','off']]);
  at('webTable','estext').click(); assert.deepEqual(cells('webTable')[2], ['Spanish','on','on']);      // and as it was
  told({webAsked:['es'],webText:['es']},{voice:{languages:['en','ro']}});
  assert.deepEqual([cells('webTable')[2], at('webTable','esspeech').title], [['Spanishasked for by a phone','on','no'], 'The chosen voice can’t speak Spanish']);
  Object.assign(caps,{publish:false}); told(); P.renderPlaces();
  assert.deepEqual(['webTable','noWeb'].map(id=>$(id).classList.contains('hide')), [true,false]);
});

const options=code=>[...at('outTable',code).options].map(o=>o.textContent+(o.disabled?' (full)':''));
const choose=(code,text)=>{ const s=at('outTable',code); s.value=s.options.find(o=>o.textContent===text).value; s.dispatchEvent(new Event('change')); };
test('the voice: an output for each language, among those of this computer', async()=>{
  assert.deepEqual(cells('outTable').map(r=>r.slice(0,2)), [['English','Default: Speakers (Realtek)'],['Romanian','Default: Speakers (Realtek)'],['Spanish','None']]);
  assert.deepEqual(options('es'), ['None','Default: Speakers (Realtek) (full)','Speakers (Realtek) (full)','Line 1/2 (USB Audio)','Line 3/4 (USB Audio)']);      // two at most, by either name
  assert.equal($('outHelp').textContent, 'Two take turns: the one not being spoken is heard');
  choose('es','Line 3/4 (USB Audio)');
  assert.deepEqual((await go()).speakers, {en:'',ro:'',es:'Line 3/4 (USB Audio)'});
  choose('ro','None'); assert.deepEqual((await go()).speakers, {en:'',es:'Line 3/4 (USB Audio)'});
  choose('es','Speakers (Realtek)');                                                   // the computer's own choice by its name: they take turns there
  assert.deepEqual((await go()).speakers, {en:'',es:''});
});

test('an output that is not plugged in keeps its place, and one the browser does not name yet is not called missing', async()=>{
  told({speakers:{en:'Hall (2- USB)'}});
  assert.equal(cells('outTable')[0][1], 'Not plugged in: Hall (2- USB)');
  assert.equal(at('outTable','en').parentNode.lastChild.disabled, true);                 // nothing to try there
  await plugged([...OUTS,device('output','h','Hall (3- USB)')]);                         // at another port, and Windows' other number
  assert.equal(cells('outTable')[0][1], 'Hall (3- USB)');
  await plugged([...OUTS,device('output','h','Hall (3- USB)'),device('output','i','Hall (4- USB)')]);
  assert.equal(cells('outTable')[0][1], 'Not plugged in: Hall (2- USB)');                // two of that make: neither is taken for it
  await plugged([...OUTS,device('output','j','Twin'),device('output','k','Twin')]);
  assert.deepEqual(options('es').slice(-2), ['Twin','Twin (2)']);
});

test('the default is another device than it was: two voices from one loudspeaker are said', async()=>{
  told({speakers:{en:'',es:'Line 1/2 (USB Audio)'}});
  const same=()=>issues().find(i=>i.key==='voice.same')?.text;
  assert.equal(same(), undefined);
  await plugged([device('output','default','Default - Line 1/2 (USB Audio)'),...OUTS.slice(2)]);
  assert.equal(same(), 'English and Spanish are spoken over each other: both are on Line 1/2 (USB Audio)');
  await plugged(OUTS); assert.equal(same(), undefined);
});

// The tag's glyphs: [screen, phone, speaker], and whether it warns.
const tag=code=>{ const w=$('tags').childNodes.find(w=>w.dataset.code===code); return [...w.querySelector('small').children.map(s=>s.className.split(' ')[1]),w.classList.contains('vain')]; };
const why=code=>{ N.setView(code); return $('laneNow').textContent; };
test('a tag lights what its language reaches, and warns when nobody gets it', ()=>{
  told({projectors:{0:['en','ro'],1:['es']},webText:['ro'],speakers:{en:'',es:'Line 3/4 (USB Audio)'}});
  assert.deepEqual(['en','ro','es'].map(tag), [['set','no','on',false],['set','on','no',false],['set','no','on',false]]);
  takePipe({projectors:2,screens:{0:1,1:1},web:null});
  assert.deepEqual(['en','ro','es'].map(tag), [['on','no','on',false],['on','on','no',false],['on','no','on',false]]);
  assert.match($('tags').firstChild.querySelector('.tag').title, /^English: projector 5000 · voice on Speakers \(Realtek\)\. Delete/);
  takePipe({projectors:1,screens:{0:1},web:null}); told({tts:false,projectors:{0:['en','ro'],1:['es']},speakers:{en:'',es:''}});
  assert.deepEqual([tag('es'), why('es')], [['set','no','set',false], '']);              // nothing is made before Start
  listening(true);
  assert.deepEqual([tag('en'), tag('es'), why('es')], [['on','no','set',false],['set','no','set',true], 'Nobody gets it: no window is open at 5001 and Speak is off']);
  takePipe({projectors:2,screens:{0:1,1:1},web:null}); assert.deepEqual([tag('es'), why('es')], [['on','no','set',false],'']);
  told({projectors:{0:[]},speakers:{es:''}},{voice:{languages:['en']}});
  assert.equal(why('es'), 'Nobody gets it: the chosen voice can’t speak it');
});

test('one that goes nowhere warns before Start too; YouTube, and a page of its own, are somewhere', ()=>{
  assert.deepEqual([tag('es'), why('es')], [['no','no','no',true], 'It goes nowhere: give it a projector, phones or an output']);
  takePipe({projectors:1,screens:{es:1},web:null}); assert.deepEqual(tag('es'), ['on','no','no',false]);
  takePipe({projectors:0,screens:{},web:null}); Object.assign(caps,{youtube:true,youtube_lang:'es'}); told(); N.renderLanes();
  assert.equal(tag('es')[3], false);
});

test('a voice made for an output that is not there is made in vain, unless phones have it', async()=>{
  listening(true); takePipe({projectors:1,screens:{0:1},web:{ok:true}});
  told({speakers:{en:'Gone'}});
  assert.deepEqual([tag('en'), why('en')], [['on','no','set',true], 'Its voice is made for nobody: its output is not plugged in']);
  told({speakers:{en:'Gone'},webText:['en'],webSpeech:['en']}); assert.equal(tag('en')[3], false);
  takePipe({projectors:0,screens:{},web:{ok:false,err:'500'}});
  assert.match(why('en'), /^Nobody gets it: no window is open at 5000, the website does not answer and its output is not plugged in$/);
});

// 3.2.0-alpha.3, and every version before it, kept the browser's id for the output and nothing else.
const kept=old=>{ localStorage.setItem('ct_audio',JSON.stringify({gain:'3',device:'',...old})); S.loadSettings(); S.settingsSettled(); };
const USB={en:'Line 3/4 (USB Audio)',ro:'Line 3/4 (USB Audio)'}, stored=()=>JSON.parse(localStorage.getItem('ct_audio'));
test('the output this browser kept, from before the table, is every spoken language’s', async()=>{
  for(const old of [{ttsOut:'u2'},{ttsOut:'u2',ttsOutName:'Line 3/4 (USB Audio)'}]){
    told(); await go(); kept(old);
    assert.deepEqual((await go()).speakers, USB);
    assert.deepEqual(['ttsOut' in stored(), 'ttsOutName' in stored()], [false,false]);
    told({speakers:{en:'Hall'}}); S.loadSettings(); S.settingsSettled();
    assert.equal(await go(), null);                                                    // once
  }
  for(const own of ['','default','communications']){ told(); await go(); kept({ttsOut:own}); assert.equal(await go(), null); }
});

test('one that is not plugged in is waited for, unless the table is given another', async()=>{
  const away=OUTS.slice(0,3);
  await plugged(away); kept({ttsOut:'u2'}); assert.equal(await go(), null);
  $('gain').value='5'; S.saveSettings(); assert.equal(stored().ttsOut, 'u2');           // what else is saved leaves it
  S.loadSettings(); S.settingsSettled(); assert.equal(await go(), null);                // and so does the page opened again
  await plugged(OUTS); assert.deepEqual((await go()).speakers, USB);
  assert.equal('ttsOut' in stored(), false);
  await plugged(away); told(); await go(); kept({ttsOut:'u2'}); await go();
  const s=at('outTable','ro'); s.value='-'; s.dispatchEvent(new Event('change'));
  assert.deepEqual((await go()).speakers, {en:''});
  await plugged(OUTS); assert.equal(await go(), null); assert.equal('ttsOut' in stored(), false);
});
