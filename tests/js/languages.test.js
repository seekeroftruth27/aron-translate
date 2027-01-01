// The picker selects translation targets only. The engine reports the detected source.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick as wait, settle} from './browser.js';
import {langBtn, langMenu, modelSel} from '../../app/static/operator/dom.js';
import {caps, LANG_NAMES} from '../../app/static/operator/caps.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import * as listen from '../../app/static/operator/listen.js';
import * as S from '../../app/static/operator/settings.js';
import {webAsked} from '../../app/static/operator/places.js';
import {chan} from '../../app/static/operator/chan.js';

before(()=>{
  Object.assign(caps,{target_languages:['hu','en'],heard_languages:['hu','en'],initial_settings:{values:{langs:'hu,en'}}});
  S.takeSettings({values:{langs:'hu,en',model:'none-fast'},
                  menu:{models:[{id:'none-fast',label:'native',provider:'Soniox'},{id:'other',label:'Other',provider:'Vendor'}],
                        voices:[],max_targets:5},
                  plan:{voice:{languages:['hu','ro','en']},models:['none-fast','other'],room:{screens:{0:['hu','en']},speakers:{}}}});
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
  assert.deepEqual(tags(),[['hu','',false],['en','',true]]);
  assert.deepEqual([$('tags').childNodes.map(w=>w.firstChild.classList.contains('source')), $('laneNow').textContent], [[false,true],'source']);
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

// The menu's languages as they show, best first; and what is offered above them.
const listed=()=>langMenu.querySelectorAll('label').filter(l=>l.style.display!=='none')
  .sort((a,b)=>(+a.style.order||0)-(+b.style.order||0)).map(l=>l.dataset.code);
const chips=()=>{ const row=langMenu.querySelector('.used'); return row.hidden ? [] : row.querySelectorAll('button').map(b=>b.dataset.code); };
const find=q=>{ const f=langMenu.querySelector('.find'); f.value=q; f.dispatchEvent(new Event('input')); return f; };

test('the menu opens ready to type, and finds a language by its own name, without its accents, the nearest first', ()=>{
  const was={...LANG_NAMES};
  Object.assign(LANG_NAMES,{ro:'Romanian', om:'Oromo', es:'Spanish', uk:'Ukrainian', en:'English', hu:'Hungarian', ht:'Haitian Creole'});
  Object.assign(caps,{target_languages:['en','es','ht','hu','om','ro','uk'], heard_languages:['en','es','hu','ro','uk']}); L.buildLangMenu();
  try{
    langBtn.click();
    assert.equal(document.activeElement, langMenu.querySelector('.find'));
    assert.deepEqual(listed(), ['en','ht','hu','om','ro','es','uk']);          // by their names in English
    assert.equal(langMenu.querySelector('.starnote').hidden, false);           // two of them Soniox does not know
    for(const [q,want] of [['rom',['ro','om']],['espanol',['es']],['Україн',['uk']],['ROMANA',['ro']],['creole',['ht']],['uk',['uk']]]){
      find(q); assert.deepEqual(listed(), want, q);
    }
    assert.equal(langMenu.querySelector('.starnote').hidden, true);            // none of them in what is found
    find('xyzzy'); assert.deepEqual([listed(), langMenu.querySelector('.none').hidden], [[], false]);
    find('espan').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));
    assert.deepEqual([L.langs, N.viewed(), langMenu.hidden], [['hu','en','es'], 'es', true]);
    langBtn.click();
    assert.deepEqual([langMenu.querySelector('.find').value, listed().length], ['', 7]);       // as new
    find('hung').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter'}));    // it is here: it is shown, never taken away
    assert.deepEqual([L.langs, N.viewed(), langMenu.hidden], [['hu','en','es'], 'hu', true]);
  }finally{
    L.setLangs(['hu','en']); Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']});
    for(const k of Object.keys(LANG_NAMES)) delete LANG_NAMES[k]; Object.assign(LANG_NAMES,was);
    L.buildLangMenu();
  }
});

test('a language used before is one click away, the last ones first', ()=>several(()=>{
  S.takeSettings({values:{langsUsed:['hu','en','es','ro','xx','fr']}, plan:S.plan});       // the server's to keep; xx: no longer written
  langBtn.click();
  assert.deepEqual(chips(), ['es','ro','fr']);               // not those that are here
  find('sp'); assert.deepEqual(chips(), []);                 // out of the way of a search
  find(''); assert.equal(chips().length, 3);
  langMenu.querySelector('.used').querySelectorAll('button')[0].click();
  assert.deepEqual([L.langs, langMenu.hidden], [['hu','en','es'], true]);
  langBtn.click();
  assert.deepEqual(chips(), ['ro','fr']);
  langBtn.click();
  S.takeSettings({values:{langsUsed:[]}, plan:S.plan});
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
    assert.deepEqual([L.langs, webAsked, N.viewed()], [['hu','en','es'], ['es'], 'en'], 'it does not take the view by itself');
    w().say({type:'ack', cid:cmds()[0].cid, ok:true}); await settle();
    assert.equal(N.viewed(),'es','the one who clicked looks at it');
    N.takeAsks({on:true, old:false, asks:[{lang:'fr',n:1}], reading:{es:2}});
    assert.deepEqual(tags().at(-1).slice(0,2), ['es','2']);                        // the phones reading it
    assert.match($('tags').childNodes.at(-1).querySelector('.tag').title, /a phone asked for it · 2 phones read it now/);
    N.takeAsks({on:true, old:false, asks:[{lang:'fr',n:1}], reading:{}});
    assert.deepEqual(tags().at(-1).slice(0,2), ['es','']);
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
