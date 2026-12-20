// The picker selects translation targets only. The engine reports the detected source.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick as wait, settle} from './browser.js';
import {langBtn, langMenu, modelSel} from '../../app/static/operator/dom.js';
import {caps} from '../../app/static/operator/caps.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import * as listen from '../../app/static/operator/listen.js';
import * as S from '../../app/static/operator/settings.js';
import {chan} from '../../app/static/operator/chan.js';


before(()=>{
  Object.assign(caps,{target_languages:['hu','en'],heard_languages:['hu','en'],initial_settings:{values:{langs:'hu,en'}}});
  S.takeSettings({values:{langs:'hu,en',model:'none-fast'},
                  menu:{models:[{id:'none-fast',label:'native',provider:'Soniox'},{id:'other',label:'Other',provider:'Vendor'}],
                        voices:[],max_targets:5},
                  plan:{voice:{languages:['hu','ro','en']},models:['none-fast','other']}});
  L.buildLangMenus();
});
function routes(text=[],speech=[]){
  S.takeSettings({values:{webText:[...text]}, plan:{...S.plan,out:{text,speech,web:!!text.length}}});
}
beforeEach(()=>{ routes(); L.takeDirection({listening:false}); });
// The tags, as the operator sees them: [code, what it says, picked?]
const $=id=>document.getElementById(id);
const tags=()=>$('tags').childNodes.map(w=>{ const b=w.querySelector('.tag'); return [w.dataset.code, b.querySelector('small').textContent, b.getAttribute('aria-selected')==='true']; });

test('the source is reported even outside the targets. It cannot be overridden',()=>{
  N.setView('en');
  assert.equal(L.activeSrc,'');
  L.takeDirection({listening:true,direction:'ro',bands:['hu','en']});
  assert.equal(L.activeSrc,'ro');
  assert.deepEqual(tags(),[['hu','',false],['en','',true]]);
  L.takeDirection({listening:true,direction:'en',bands:['hu']});
  assert.deepEqual(tags(),[['hu','',false],['en','source',true]]);
  assert.deepEqual(L.langs,['hu','en']);
  assert.equal(L.setAutoFlip,undefined);
});
const SIX=['hu','en','ro','de','fr','es'];
function several(f){
  Object.assign(caps,{target_languages:SIX, heard_languages:SIX}); L.buildLangMenu();
  try{ f(); }
  finally{ L.setLangs(['hu','en']); Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']}); L.buildLangMenu(); }
}
const tick=code=>{
  const cb=langMenu.querySelectorAll('label').find(l=>l.dataset.code===code).querySelector('input');
  cb.checked=!cb.checked; cb.dispatchEvent(new Event('change'));
};

test('three to five languages, a language added shows, and a sixth is refused', ()=>several(()=>{
  langBtn.click();
  assert.equal(langMenu.hidden, false);
  tick('ro');
  assert.deepEqual(L.langs,['hu','en','ro']);
  assert.equal(L.activeSrc,'');
  assert.deepEqual([langMenu.hidden, N.viewed(), tags().map(t=>t[0])], [true, 'ro', ['hu','en','ro']]);   // its tag shows it
  for(const c of ['de','fr']) tick(c);
  assert.deepEqual([L.langs, langBtn.disabled, $('tagCount').textContent], [['hu','en','ro','de','fr'], true, '5 of 5']);
  tick('es');                                               // a sixth: refused, nothing pushed out
  assert.deepEqual(L.langs, ['hu','en','ro','de','fr']);
}));

test("Remove, in a language's settings, takes it and its website away", ()=>several(()=>{
  Object.assign(caps,{publish:true});
  try{
    L.setLangs(['hu','en','ro']);
    N.setView('ro');
    $('laneWeb').click(); $('laneSet').click();
    assert.deepEqual([N.webText, $('laneSettings').hidden, $('lsetTitle').textContent, $('lsetRemove').textContent],
                     [['ro'], false, 'For ro only', 'Remove ro']);
    $('lsetRemove').click();
    assert.deepEqual(L.langs,['hu','en']);
    routes(); // the engine removes the retired target from the accepted routes
    assert.deepEqual([L.langs, N.webText, N.viewed(), $('laneSettings').hidden], [['hu','en'], [], 'hu', true]);
  }finally{ delete caps.publish; }
}));

test("each language's website: captions and speech, only where the website and a voice are", ()=>several(()=>{
  L.setLangs(['hu','en','ro']);
  Object.assign(caps,{publish:false, tts:true});
  try{
    N.setView('en'); $('laneWeb').click();
    assert.deepEqual([N.webText, N.laneOut(), $('laneWeb').classList.contains('hide')], [[], {text:[], speech:[],web:false}, true]);   // no website: nothing
    caps.publish=true; N.renderLanes();
    $('laneWeb').click();
    assert.deepEqual(N.webText,['en']);
    assert.equal(N.webOn(),false,'until accepted');
    routes(['en']);
    $('laneSpeech').click();
    assert.deepEqual(N.webSpeech,['en']);
    N.setView('hu'); $('lsetWeb').checked=true; $('lsetWeb').dispatchEvent(new Event('change'));
    assert.deepEqual(N.webText,['en','hu']);
    routes(['hu','en'],['en']);
    assert.deepEqual([N.laneOut(), $('laneWeb').getAttribute('aria-pressed'), N.webOn()],
                     [{text:['hu','en'], speech:['en'],web:true}, 'true', true]);
    caps.tts=false; routes(['hu','en']);
    assert.deepEqual(N.laneOut().speech, []);                                       // speech needs a voice
  }finally{ Object.assign(caps,{publish:false, tts:false}); N.takeLanes('webText',[]); N.takeLanes('webSpeech',[]); }
}));

// A phone plays a clip from its caption's line (2026-12-15: with the captions off the speech was
// still made, paid for and heard by no one).
test("a language's speech goes with its captions: off, it rests and says why", ()=>several(()=>{
  L.setLangs(['hu','en','ro']);
  Object.assign(caps,{publish:true, tts:true});
  try{
    N.setView('en');
    assert.deepEqual([$('laneSpeech').disabled, $('lsetSpeech').disabled], [true, true]);
    assert.match($('laneSpeech').title, /Turn on en captions first/);
    $('laneWeb').click(); routes(['en']);
    assert.deepEqual([$('laneSpeech').disabled, $('lsetSpeech').disabled], [false, false]);
    $('laneSpeech').click();
    assert.deepEqual([N.webText,N.webSpeech],[['en'],['en']]);
    routes(['en'],['en']);
    assert.deepEqual(N.laneOut(), {text:['en'], speech:['en'],web:true});
    $('laneWeb').click();                                                          // the captions off: the speech with them
    assert.deepEqual(N.webText,[]);
    routes();
    assert.deepEqual([N.laneOut(), N.webSpeech, $('laneSpeech').disabled], [{text:[], speech:[],web:false}, ['en'], true]);
    $('laneWeb').click();                                                          // and on: as it was left
    assert.deepEqual([N.webText,N.webSpeech],[['en'],['en']]);
    routes(['en'],['en']);
    assert.deepEqual(N.laneOut(), {text:['en'], speech:['en'],web:true});
  }finally{ Object.assign(caps,{publish:false, tts:false}); N.takeLanes('webText',[]); N.takeLanes('webSpeech',[]); }
}));

test('multiple model-only translation targets are allowed together',()=>several(()=>{
  S.takeSettings({values:{langs:'hu,en,de'},plan:{...S.plan,router_available:false}});
  assert.deepEqual(L.langs,['hu','en','de']);
  assert.equal($('routerBox').disabled,true);
  S.takeSettings({values:{langs:'hu,en,ro'},plan:{...S.plan,router_available:true}});
  assert.equal($('routerBox').disabled,false);
}));

test('the × on a tag takes its language away: at once, or while listening at a second click', async()=>{
  Object.assign(caps,{target_languages:SIX, heard_languages:SIX, stt_stream:true}); L.buildLangMenu();
  const wrap=code=>$('tags').childNodes.find(w=>w.dataset.code===code), x=code=>wrap(code).querySelector('.tagx');
  try{
    L.setLangs(['hu','en','ro','de']);
    x('ro').click();
    assert.deepEqual(L.langs, ['hu','en','de']);
    wrap('de').querySelector('.tag').dispatchEvent(Object.assign(new Event('keydown'),{key:'Delete'}));
    assert.deepEqual(L.langs, ['hu','en']);
    await listen.start(); await settle();
    assert.equal(listen.listening, true);
    x('en').click();                                            // listening: it asks
    assert.deepEqual([L.langs, tags()[1][1], wrap('en').classList.contains('arm'), x('en').title],
                     [['hu','en'], 'remove?', true, 'Click again to remove en']);
    wait(N.ARM_MS);                                             // and forgets
    assert.deepEqual([tags()[1][1]==='remove?', wrap('en').classList.contains('arm')], [false, false]);
    x('en').click(); x('en').click();
    assert.deepEqual([L.langs, x('hu').hidden], [['hu'], true]);   // the last one stays
  }finally{
    if(listen.listening) listen.stop();
    L.setLangs(['hu','en']); Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']}); delete caps.stt_stream; L.buildLangMenu();
  }
});
test("another window's change: a Model and the languages it allows, in any order", async()=>{
  const was={model:modelSel.value, target:caps.target_languages, heard:caps.heard_languages, router:caps.router, table:caps.model_languages};
  Object.assign(caps,{router:true, target_languages:['hu','en','ro','hy'], heard_languages:['hu','en','ro'],
                      model_languages:{default:['hu','en','ro','hy'], 'none-fast':['hu','en','ro']}}); L.buildLangMenu();
  const w=()=>B.sockets.filter(s=>s.url.endsWith('/ws')).at(-1);
  const model=[...modelSel.options].find(o=>o.value!=='none-fast').value;
  try{
    modelSel.value='none-fast'; modelSel.dispatchEvent(new Event('change'));
    chan.open(); w().up(); w().say({type:'welcome', protocol:1, epoch:'e7', seq:0, role:'operator'});
    S.settingsSettled();
    w().say({type:'settings.changed', seq:7001, at:1, data:{by:'another', changes:{langs:'hu,en,hy', model},plan:{...S.plan,models:[model],targets:caps.target_languages}}});
    assert.deepEqual([modelSel.value, L.langs], [model, ['hu','en','hy']]);
    assert.equal([...modelSel.options].find(o=>o.value==='none-fast').disabled,true);
    w().say({type:'settings.changed', seq:7002, at:1, data:{by:'another', changes:{langs:'hu,en,ro', model:'none-fast', router:false},plan:{...S.plan,models:['none-fast',model],targets:['hu','en','ro']}}});
    assert.deepEqual([modelSel.value, L.langs], ['none-fast', ['hu','en','ro']]);
  }finally{
    modelSel.value=was.model; modelSel.dispatchEvent(new Event('change')); L.setLangs(['hu','en']);
    Object.assign(caps,{router:was.router, target_languages:was.target, heard_languages:was.heard, model_languages:was.table}); L.buildLangMenu();
  }
});

// Languages on request (aron/asks.py): a phone on the website asks for one, and its tag waits
// under the others. A click answers the server; the settings it sends back add the language.
test('a language asked for on the website waits under the tags: a click adds it, the × turns it down', async()=>{
  Object.assign(caps,{target_languages:SIX, heard_languages:SIX, publish:true}); L.buildLangMenu();
  const w=()=>B.sockets.filter(s=>s.url.endsWith('/ws')).at(-1);
  const asked=()=>$('asks').childNodes.map(x=>[x.dataset.code, x.querySelector('small').textContent]);
  const cmds=()=>w().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd' && m.name.startsWith('asks.'));
  const say=(seq,changes,plan={})=>w().say({type:'settings.changed', seq, at:1, data:{changes, plan:{...S.plan,...plan}}});
  try{
    chan.open(); w().up(); w().say({type:'welcome', protocol:1, epoch:'e8', seq:0, role:'operator'});
    S.settingsSettled();
    // what the tests before left unanswered is answered: a setting in flight is not overwritten
    for(const m of B.sockets.flatMap(x=>x.sent).map(x=>{ try{ return JSON.parse(x); }catch(e){ return {}; } }))
      if(m.type==='cmd') w().say({type:'ack', cid:m.cid, ok:true});
    await settle();
    N.setView('en');
    N.takeAsks({on:true, old:false, asks:[{lang:'es',n:2},{lang:'fr',n:1}], reading:{}});
    assert.deepEqual([asked(), $('asksHead').hidden], [[], true], 'off: nothing shown');
    say(8001,{webAsk:true});
    assert.deepEqual([asked(), $('asksHead').hidden, $('askAutoWrap').classList.contains('hide')],
                     [[['es','2'],['fr','1']], false, false]);
    assert.match($('asks').childNodes[0].querySelector('.tag').title, /2 phones on the website ask for it\. Click to add it/);
    assert.match($('asks').childNodes[1].querySelector('.tag').title, /1 phone on the website asks for it/);
    $('asks').childNodes[0].querySelector('.tag').click();
    assert.deepEqual(cmds().map(m=>[m.name,m.args]), [['asks.accept',{lang:'es'}]]);
    // the server's answer: the language, marked as one that came on request, then the ack
    say(8002,{webAsked:['es'], langs:'hu,en,es', webText:['es']},{out:{text:['es'],speech:[],web:true}});
    assert.deepEqual([L.langs, N.webAsked, N.viewed()], [['hu','en','es'], ['es'], 'en'], 'it does not take the view by itself');
    w().say({type:'ack', cid:cmds()[0].cid, ok:true}); await settle();
    assert.equal(N.viewed(),'es','the one who clicked looks at it');
    N.takeAsks({on:true, old:false, asks:[{lang:'fr',n:1}], reading:{es:2}});
    assert.deepEqual(tags().at(-1).slice(0,2), ['es','2']);                        // the phones reading it
    assert.match($('tags').childNodes.at(-1).querySelector('.tag').title, /It came on request\. 2 phones read it now/);
    N.takeAsks({on:true, old:false, asks:[{lang:'fr',n:1}], reading:{}});
    assert.deepEqual(tags().at(-1).slice(0,2), ['es','asked']);
    $('asks').childNodes[0].querySelector('.tagx').click();
    assert.deepEqual(cmds().at(-1).args, {lang:'fr'});
    assert.equal(cmds().at(-1).name, 'asks.dismiss');
    N.takeAsks({on:true, old:true, asks:[], reading:{}});
    assert.deepEqual([asked(), $('asksHead').hidden], [[], true]);
    assert.match($('askHelp').textContent, /upload web\/captions again/);
  }finally{
    N.takeAsks({on:false, old:false, asks:[], reading:{}});
    say(8009,{webAsk:false, webAsked:[], webText:[], langs:'hu,en'},{out:{text:[],speech:[],web:false}});
    L.setLangs(['hu','en']); Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']}); delete caps.publish; L.buildLangMenu();
  }
});
