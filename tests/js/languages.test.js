// Swap and Auto are one split button with the Mic's rule: doing it by hand turns Auto off, and
// only Auto turns it back on (app/static/operator/languages.js). The languages are tags beside
// the transcript, each with its own column and website (app/static/operator/lanes.js).
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {B, tick as wait, settle} from './browser.js';
import {autoBtn, langBtn, langMenu, modelSel, swapBtn} from '../../app/static/operator/dom.js';
import {caps} from '../../app/static/operator/caps.js';
import * as L from '../../app/static/operator/languages.js';
import * as N from '../../app/static/operator/lanes.js';
import {routerOn, sonioxWrites, sxCaption} from '../../app/static/operator/lights.js';
import * as listen from '../../app/static/operator/listen.js';
import * as S from '../../app/static/operator/settings.js';
import {chan} from '../../app/static/operator/chan.js';

let saved=0;
before(()=>{
  Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']});
  langBtn.dataset.want='hu,en'; L.buildLangMenus();
  const set=localStorage.setItem; localStorage.setItem=(k,v)=>{ if(k==='ct_settings') saved++; set(k,v); };
});
beforeEach(()=>{ L.savedAutoFlip(true); if(L.activeSrc!=='hu') swapBtn.click(); L.savedAutoFlip(true); saved=0; });

test('a pair to swap', ()=>{ assert.deepEqual([L.langs, L.activeSrc, L.autoFlip], [['hu','en'], 'hu', true]); });

// The tags, as the operator sees them: [code, what it says, picked?]
const $=id=>document.getElementById(id);
const tags=()=>$('tags').childNodes.map(w=>{ const b=w.querySelector('.tag'); return [w.dataset.code, b.querySelector('small').textContent, b.getAttribute('aria-selected')==='true']; });

test('a tag for each language; Swap names the one spoken, and its tag says so', ()=>{
  N.setView('en');
  assert.deepEqual([tags(), $('spokenNow').textContent, $('tagCount').textContent], [[['hu','source',false], ['en','',true]], 'HU', '2 of 5']);
  assert.match($('tags').childNodes[0].querySelector('.tag').title, /being spoken now/);
  swapBtn.click();
  assert.deepEqual([tags(), $('spokenNow').textContent, $('laneNow').textContent], [[['hu','',false], ['en','source',true]], 'EN', 'source']);
  assert.match($('tags').childNodes[1].querySelector('.tag').title, /set by hand \(Auto is off\)/);
  N.setView('hu');
  assert.deepEqual([tags()[0], $('laneName').textContent, $('laneNow').textContent], [['hu','',true], 'hu', '']);
});

// Where Soniox writes the captions each goes by the language its words were in: the source follows
// the speaker by itself, and Swap and Auto rest (2026-12-14: Auto off held the tags on Romanian
// through an English podcast, while every caption was right).
test('under the Router the source follows the speaker by itself: Swap and Auto rest', ()=>{
  const was=caps.router; caps.router=true;
  try{
    L.savedAutoFlip(false);
    $('routerBox').checked=true; L.renderLangUI();
    assert.deepEqual([routerOn(), swapBtn.disabled, autoBtn.disabled, autoBtn.getAttribute('aria-pressed'), L.follows()],
                     [true, true, true, 'true', true]);
    assert.match(autoBtn.title, /Always on here/);
    assert.match(swapBtn.title, /follows the speaker by itself/);
    assert.match($('tags').childNodes[0].querySelector('.tag').title, /being spoken now/);
    swapBtn.click();                                       // resting: nothing moves
    assert.deepEqual([L.activeSrc, L.autoFlip], ['hu', false]);
    $('routerBox').checked=false; L.renderLangUI();        // a Model alone: Auto's word holds again
    assert.deepEqual([swapBtn.disabled, autoBtn.getAttribute('aria-pressed'), L.follows()], [false, 'false', false]);
  }finally{ caps.router=was; $('routerBox').checked=false; L.savedAutoFlip(true); L.renderLangUI(); }
});

test('a swap turns Auto off, and is kept', ()=>{
  swapBtn.click();
  assert.deepEqual([L.activeSrc, L.autoFlip, saved], ['en', false, 1]);
});

test('Auto stays off until it is tapped', ()=>{
  swapBtn.click(); swapBtn.click();
  assert.equal(L.autoFlip, false);
  autoBtn.click();
  assert.equal(L.autoFlip, true);
  swapBtn.click();
  assert.equal(L.autoFlip, false);
});

// Three to five: each after the first ticked has a band of its own, and the band of the one
// being spoken carries the first (aron/pipeline/direction.py).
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

test('three to five languages, a band each after the first; a language added shows, and a sixth is refused', ()=>several(()=>{
  langBtn.click();
  assert.equal(langMenu.hidden, false);
  tick('ro');
  assert.deepEqual([L.langs, L.several(), L.sttHints()], [['hu','en','ro'], true, ['hu','en','ro']]);
  assert.deepEqual(['hu','en','ro'].map(L.bandsFor), [['en','ro'], ['hu','ro'], ['en','hu']]);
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
    assert.deepEqual([L.langs, N.webText, N.viewed(), $('laneSettings').hidden], [['hu','en'], [], 'hu', true]);
  }finally{ delete caps.publish; }
}));

test('three or more: Swap names the next one ticked as spoken, and Auto goes off', ()=>several(()=>{
  L.setLangs(['hu','en','ro']);
  const spoken=[];
  for(let i=0;i<3;i++){ swapBtn.click(); spoken.push(L.activeSrc); }
  assert.deepEqual([spoken, L.autoFlip], [['en','ro','hu'], false]);
}));

test('a page opening on three languages has their tags and the Bands knob', ()=>several(()=>{
  langBtn.dataset.want='hu,en,ro'; L.buildLangMenus();
  try{
    assert.deepEqual([L.langs, tags().map(t=>t[0]), document.getElementById('bandsWrap').classList.contains('hide')],
                     [['hu','en','ro'], ['hu','en','ro'], false]);
  }finally{ langBtn.dataset.want='hu,en'; }
}));

// The website, language by language: what the engine is told (aron/transcript.py out.text, out.speech).
test("each language's website: captions and speech, only where the website and a voice are", ()=>several(()=>{
  L.setLangs(['hu','en','ro']);
  Object.assign(caps,{publish:false, tts:true});
  try{
    N.setView('en'); $('laneWeb').click();
    assert.deepEqual([N.webText, N.laneOut(), $('laneWeb').classList.contains('hide')], [[], {text:[], speech:[]}, true]);   // no website: nothing
    caps.publish=true; N.renderLanes();
    $('laneWeb').click(); $('laneSpeech').click();
    N.setView('hu'); $('lsetWeb').checked=true; $('lsetWeb').dispatchEvent(new Event('change'));
    assert.deepEqual([N.laneOut(), $('laneWeb').getAttribute('aria-pressed'), N.webOn()],
                     [{text:['hu','en'], speech:['en']}, 'true', true]);
    caps.tts=false;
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
    $('laneWeb').click();
    assert.deepEqual([$('laneSpeech').disabled, $('lsetSpeech').disabled], [false, false]);
    $('laneSpeech').click();
    assert.deepEqual(N.laneOut(), {text:['en'], speech:['en']});
    $('laneWeb').click();                                                          // the captions off: the speech with them
    assert.deepEqual([N.laneOut(), N.webSpeech, $('laneSpeech').disabled], [{text:[], speech:[]}, ['en'], true]);
    $('laneWeb').click();                                                          // and on: as it was left
    assert.deepEqual(N.laneOut(), {text:['en'], speech:['en']});
  }finally{ Object.assign(caps,{publish:false, tts:false}); N.takeLanes('webText',[]); N.takeLanes('webSpeech',[]); }
}));

// The stream stays: it is told, and the server has Soniox told in the gap after a sentence
// (aron/transcript.py _page_said). Until 2026-12-15 the page closed it and opened another.
test('the languages changed while listening: told on the open stream, as the press leaves things', async()=>{
  const was=caps.target_languages, heardWas=caps.heard_languages;
  Object.assign(caps,{stt_stream:true, target_languages:['hu','en','ro','de'], heard_languages:['hu','en','ro','de']}); L.buildLangMenu();
  const streams=()=>B.sockets.filter(s=>s.url.endsWith('/stt-stream'));
  try{
    await listen.start(); await settle();
    const old=streams().at(-1); old.up(); old.say({engine:true});
    const told=()=>old.sent.slice(1).filter(x=>typeof x==='string').map(x=>JSON.parse(x));
    L.setLangs(['hu','en','ro','de']); L.setLangs(['hu','en','ro']); assert.deepEqual(told(), []);
    wait(0);                                                                // once, as it ended
    assert.deepEqual(told().map(m=>[m.type, m.engine.langs, m.hints, m.translate_to]), [['page', ['hu','en','ro'], ['hu','en','ro'], null]]);
    assert.equal(streams().at(-1), old);
    // the same set again is no change
    L.setLangs(['hu','en','ro']); wait(0); assert.equal(told().length, 1);
  }finally{
    listen.stop(); L.setLangs(['hu','en']);
    Object.assign(caps,{stt_stream:false, target_languages:was, heard_languages:heardWas}); L.buildLangMenu();
  }
});

// 2026-12-16: captions had "Yes." and "Amen." the Original had not: on Soniox v6 a stream that only
// hears leaves out what one that translates does not.
test("three languages, and Soniox writes: the Original's stream translates too, into one not ticked", async()=>{
  const was={model:modelSel.value, target:caps.target_languages, heard:caps.heard_languages}, all=['hu','en','ro','es','fr'];
  Object.assign(caps,{stt_stream:true, target_languages:all, heard_languages:all}); L.buildLangMenu();
  const pick=v=>{ modelSel.value=v; modelSel.dispatchEvent(new Event('change')); };
  try{
    L.setLangs(['hu','en','ro']); pick('none-fast');
    await listen.start(); await settle();
    const ws=B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1); ws.up(); ws.say({engine:true});
    const into=()=>{ wait(0); return JSON.parse(ws.sent.filter(x=>typeof x==='string').at(-1)).translate_to; };
    const got=[into()];
    for(const langs of [['hu','en','ro','es'], ['hu','ro','es'], all, ['hu','en'], ['hu','en','ro']]){ L.setLangs(langs); got.push(into()); }
    pick(was.model); got.push(into());                                     // a Model writes them: one stream, and it only hears
    assert.deepEqual(got, ['es','fr','en','de','auto','es',null]);
  }finally{
    listen.stop(); pick(was.model); L.setLangs(['hu','en']);
    Object.assign(caps,{stt_stream:false, target_languages:was.target, heard_languages:was.heard}); L.buildLangMenu();
  }
});

// A language ticked joins the captions in the gap after the sentence being said, and the wall's
// bands go with the captions, in any window (2026-12-15).
test("the wall's bands are those the server's captions are in, while it listens", ()=>several(()=>{
  const w=()=>B.sockets.filter(s=>s.url.endsWith('/ws')).at(-1);
  const bands=()=>w().sent.map(x=>JSON.parse(x)).filter(m=>m.name==='wall.pace').map(m=>m.args.bands).at(-1);
  let seq=8000;
  const state=s=>w().say({type:'transcript.state', seq:++seq, at:1, data:{listening:true, session:'another', audio:true, client:'another page', ...s}});
  chan.open(); w().up(); w().say({type:'welcome', protocol:1, epoch:'e8', seq:0, role:'operator'});
  try{
    L.setLangs(['hu','en','ro']); state({bands:['en','ro']}); const was=bands();
    L.setLangs(['hu','en','ro','de']); const ticked=bands();
    state({bands:['en','ro','de']}); const taken=bands();
    L.setLangs(['hu','en']); const away=bands();
    state({}); const one=bands();
    state({listening:false}); L.setLangs(['hu','en','ro','de']);             // nobody listens: at once
    assert.deepEqual([was, ticked, taken, away, one, bands()], [2, 2, 3, 3, 1, 3]);
  }finally{ state({listening:false, audio:false}); }
}));

// Another window's change moves the controls here, one after the other: the Model first, since
// it says which languages can be ticked (2026-12-15: the languages went first, and "none, fast"
// threw out the one it does not hear, which the Model that came with them does write).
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
    w().say({type:'settings.changed', seq:7001, at:1, data:{by:'another', changes:{langs:'hu,en,hy', model}}});
    assert.deepEqual([modelSel.value, L.langs], [model, ['hu','en','hy']]);
    w().say({type:'settings.changed', seq:7002, at:1, data:{by:'another', changes:{langs:'hu,en,ro', model:'none-fast', router:false}}});
    assert.deepEqual([modelSel.value, L.langs], ['none-fast', ['hu','en','ro']]);
  }finally{
    modelSel.value=was.model; modelSel.dispatchEvent(new Event('change')); L.setLangs(['hu','en']);
    Object.assign(caps,{router:was.router, target_languages:was.target, heard_languages:was.heard, model_languages:was.table}); L.buildLangMenu();
  }
});

test('before each language had its own, the one Web switch said for them all', ()=>{
  N.savedLanes({langs:'ro,en', tts:true}, true);
  assert.deepEqual([N.webText, N.webSpeech], [['ro','en'], ['ro','en']]);
  N.savedLanes({langs:'ro,en', tts:false}, true);
  assert.deepEqual([N.webText, N.webSpeech], [['ro','en'], []]);
  N.savedLanes({langs:'ro,en', webText:['en'], webSpeech:[]}, true);                 // saved: as saved
  assert.deepEqual([N.webText, N.webSpeech], [['en'], []]);
  N.savedLanes({langs:'ro,en'}, false);
  assert.deepEqual([N.webText, N.webSpeech], [[], []]);
});

// 2026-12-15: none, fast was not offered with three or more. It costs no translator: each
// language has a Soniox stream of its own, as under the Router, and nothing checks it.
test('three or more under none, fast: a Soniox stream each, no model, and what it costs', ()=>several(()=>{
  const was={model:modelSel.value, router:caps.router}; caps.router=true;
  const pick=v=>{ modelSel.value=v; modelSel.dispatchEvent(new Event('change')); };
  const offered=()=>[...modelSel.options].find(o=>o.value==='none-fast').disabled===false;
  try{
    L.setLangs(['hu','en','ro']);
    $('routerBox').checked=true;
    assert.deepEqual([offered(), $('modelHelp').textContent], [true, '']);
    pick('none-fast');
    assert.deepEqual([modelSel.value, L.langs, $('routerBox').checked, $('routerBox').disabled], ['none-fast', ['hu','en','ro'], false, true]);
    assert.match($('modelHelp').textContent, /no model to pay for.*a Soniox stream of its own.*once for each language/);
    assert.deepEqual([sonioxWrites(), sxCaption(), listen.sonioxTranslateWanted()], [true, false, false]);   // the page's own stream writes none of them
    assert.deepEqual([swapBtn.disabled, autoBtn.disabled, $('paceSeg').classList.contains('locked'), $('paceHelp').textContent],
                     [true, true, true, 'Not used with none, fast: Soniox’s own segments set the captions.']);
    L.setLangs(['hu','en']);                               // two: this stream translates both ways, as ever
    assert.deepEqual([modelSel.value, sxCaption(), $('paceSeg').classList.contains('locked'), /stream of its own/.test($('modelHelp').textContent)],
                     ['none-fast', true, true, false]);
    tick('de');                                            // a third again: none, fast stays
    assert.deepEqual([modelSel.value, L.langs], ['none-fast', ['hu','en','de']]);
  }finally{ caps.router=was.router; $('routerBox').checked=false; pick(was.model); }
}));

test('with a Soniox key alone three languages are captioned all the same', ()=>several(()=>{
  const was={model:modelSel.value, anthropic:caps.anthropic, openai:caps.openai, gemini:caps.gemini, xai:caps.xai};
  Object.assign(caps,{anthropic:false, openai:false, gemini:false, xai:false});
  try{
    modelSel.value='none-fast'; modelSel.dispatchEvent(new Event('change'));
    tick('ro');
    assert.deepEqual([L.langs, modelSel.value, [...modelSel.options].filter(o=>!o.disabled).map(o=>o.value)], [['hu','en','ro'], 'none-fast', ['none-fast']]);
  }finally{ const {model,...keys}=was; Object.assign(caps,keys); modelSel.value=model; modelSel.dispatchEvent(new Event('change')); }
}));

test('with three languages the Router gives each a Soniox stream of its own, and says what it costs', ()=>several(()=>{
  const was=caps.router; caps.router=true;
  try{
    L.setLangs(['hu','en','ro']);
    $('routerBox').checked=true;
    assert.deepEqual([$('routerBox').disabled, /a Soniox stream of its own/.test($('routerHelp').textContent), /once for each language/.test($('routerHelp').textContent),
                      routerOn(), sxCaption()],
                     [false, true, true, true, false]);       // the page's own stream only hears: its units are the rows
    L.setLangs(['hu','en']);
    assert.deepEqual([/stream of its own/.test($('routerHelp').textContent), routerOn(), sxCaption()], [false, true, true]);
  }finally{ caps.router=was; $('routerBox').checked=false; }
}));

// A language Soniox does not hear (Armenian, here) was a reason to drop every other one: adding it
// put it in their place (2026-12-14). It joins them, and is captioned, never spoken.
function withUnheard(f){
  Object.assign(caps,{target_languages:['hu','en','ro','hy','am'], heard_languages:['hu','en','ro']}); L.buildLangMenu();
  try{ f(); }
  finally{ L.setLangs(['hu','en']); Object.assign(caps,{target_languages:['hu','en'], heard_languages:['hu','en']}); L.buildLangMenu(); }
}
test('a language Soniox does not hear joins the others, and Swap passes it by', ()=>withUnheard(()=>{
  tick('hy');
  assert.deepEqual([L.langs, L.sttHints(), tags().map(t=>t[0])], [['hu','en','hy'], ['hu','en'], ['hu','en','hy']]);
  assert.match($('routerHelp').textContent, /hy: the model translates every line/);
  const spoken=[];
  for(let i=0;i<3;i++){ swapBtn.click(); spoken.push(L.activeSrc); }
  assert.deepEqual(spoken, ['en','hu','en']);
  tick('ro');
  assert.deepEqual(L.langs, ['hu','en','hy','ro']);
}));
test('with one that can be spoken there is nothing to swap or follow', ()=>withUnheard(()=>{
  L.setLangs(['en','hy']);
  assert.deepEqual([L.activeSrc, swapBtn.disabled, autoBtn.disabled, L.sttHints()], ['en', true, true, ['en']]);
  assert.match(swapBtn.title, /never spoken/);
  L.setLangs(['hy']);
  tick('en');                                              // added after it: English is still the one spoken
  assert.deepEqual([L.langs, L.activeSrc], [['hy','en'], 'en']);
}));
// 2026-12-15: with three languages the Router was on and the line under the ribbon said "Pace Pronto",
// for the Original's rows alone followed the bar. Where Soniox's segments make every caption the bar
// rests, whatever it was left on: the line, the record and the server are told the same, and the
// rows are cut as Moderato cuts them.
test('the Pace rests wherever Soniox makes every caption, and all that shows it says so', ()=>withUnheard(()=>{
  const was={model:modelSel.value, router:caps.router, pace:$('pace').value}; caps.router=true;
  const set=(langs,model,router)=>{
    modelSel.value=was.model; $('routerBox').checked=false; L.setLangs(langs);
    modelSel.value=model; modelSel.dispatchEvent(new Event('change'));
    $('routerBox').checked=router; $('routerBox').dispatchEvent(new Event('change'));
  };
  const buttons=()=>$('paceSeg').querySelectorAll('button').map(b=>b.disabled);
  const RESTS=[true, 'Soniox segments', 'Moderato'];
  try{
    for(const [bar,name] of [['1','Pronto'],['3','Lento']]){
      $('pace').value=bar;
      const FOLLOWS=[false, name, name];
      for(const [langs,model,router,want] of [
        [['en'],                'none-fast', false, RESTS],  [['en'],                was.model, true, RESTS],  [['en'],                was.model, false, FOLLOWS],
        [['hu','en'],           'none-fast', false, RESTS],  [['hu','en'],           was.model, true, RESTS],  [['hu','en'],           was.model, false, FOLLOWS],
        [['hu','en','ro'],      'none-fast', false, RESTS],  [['hu','en','ro'],      was.model, true, RESTS],  [['hu','en','ro'],      was.model, false, FOLLOWS],
        [['hu','en','ro','hy'], was.model,   true,  FOLLOWS],[['en','hy'],           was.model, true, FOLLOWS]]){   // a language the Model writes: cut by the Pace
        set(langs,model,router);
        assert.deepEqual([$('pace').disabled, $('paceV').textContent, listen.pace().name], want, [bar,langs,model,router].join(' '));
        assert.deepEqual([listen.paceName(), new Set(buttons()).size, buttons()[0]], [want[1], 1, want[0]]);
        assert.equal($('pace').value, bar);                  // kept for when a Model writes again
      }
    }
    set(['hu','en','ro','hy'], was.model, true);
    assert.match($('paceHelp').textContent, /^For hy only: Soniox’s own segments set the others\. About 10–14 words/);
    set(['hu','en','ro'], was.model, true);
    assert.equal($('paceHelp').textContent, 'Not used with the Decision Router: Soniox’s own segments set the captions.');
  }finally{ set(['hu','en'], was.model, false); caps.router=was.router; $('pace').value=was.pace; S.syncRouterUI(); }
}));
// A page opened again kept only the last one ticked, when Soniox does not hear one of them.
test('a page opening on languages Soniox does not all hear keeps them all', ()=>withUnheard(()=>{
  try{
    for(const [want,src] of [['hu,en,hy','hu'], ['hy,en,ro','en']]){
      langBtn.dataset.want=want; L.buildLangMenus();
      assert.deepEqual([L.langs.join(','), L.activeSrc, tags().map(t=>t[0]).join(',')], [want, src, want]);
    }
    langBtn.dataset.want='hy,am'; L.buildLangMenus();        // nothing could be spoken: one, into which anything goes
    assert.deepEqual(L.langs, ['am']);
  }finally{ langBtn.dataset.want='hu,en'; }
}));
// none, fast writes only what Soniox does: such a language is not offered under it, and it is not
// offered with one.
test('under none, fast a language Soniox does not write cannot be ticked', ()=>withUnheard(()=>{
  const was=modelSel.value, pick=v=>{ modelSel.value=v; modelSel.dispatchEvent(new Event('change')); };
  const box=c=>langMenu.querySelectorAll('label').find(l=>l.dataset.code===c).querySelector('input');
  caps.model_languages={default:['hu','en','ro','hy','am'], 'none-fast':['hu','en','ro']};
  try{
    L.setLangs(['hu','en','ro','hy']);
    assert.equal([...modelSel.options].find(o=>o.value==='none-fast').disabled, true);
    L.setLangs(['hu','en','ro']);
    assert.equal([...modelSel.options].find(o=>o.value==='none-fast').disabled, false);
    pick('none-fast');
    assert.deepEqual([box('hy').disabled, box('ro').disabled], [true, false]);
  }finally{ pick(was); delete caps.model_languages; }
}));
test('two that Soniox does not hear, and none it does: the newest', ()=>withUnheard(()=>{
  L.setLangs(['hy']);
  tick('am');
  assert.deepEqual(L.langs, ['am']);
  L.setLangs(['hy','am','en']);
  assert.deepEqual([L.langs, L.activeSrc], [['hy','am','en'], 'en']);
}));

// The × on a tag (2026-12-14: Remove was only in the tag's settings).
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
