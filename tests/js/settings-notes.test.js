// The notes in Settings. What hears is named, also where there is nothing to choose; and a note is a few
// words: what a setting gains, what it costs or when to use it. How it works is in the README.
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {B, settle, ROOT, parse} from './browser.js';

const $=id=>document.getElementById(id), text=id=>$(id).textContent, hidden=id=>$(id).classList.contains('hide');
const MODELS=[{id:'none-fast',label:'none, fast',provider:'Soniox'},{id:'terra',label:'Terra',provider:'OpenAI'}];
const CAPS={languages:{en:'English',ro:'Romanian',la:'Latin'}, target_languages:['en','ro','la'], heard_languages:['en','ro'],
            stt:true, stt_stream:true, soniox_models:['stt-rt-v6'], soniox_model:'stt-rt-v6', tts:true, publish:true, propresenter:true,
            router:true, router_model:'gpt-6-luna', voice_fit:{shorten:'claude',luna:true}, voiceprint:true};
const VOICE={fit:'condense', clauses:true, clone:true, accent:true, expression:true, delay_s:12, languages:['en','ro']};
let C, S;
/** The page as the server has it. */
function set(values, plan={}){
  S.takeSettings({values:{langs:'en',model:'terra',router:false,ttsProv:'el',pace:2,...values},
    menu:{max_targets:5, models:MODELS, voices:[{id:'el',label:'ElevenLabs v4 Turbo',provider:'elevenlabs'}]},
    plan:{models:MODELS.map(m=>m.id), targets:['en','ro','la'], voice:VOICE, router_available:true, native:false, all_native:false, ...plan}});
}
before(async()=>{
  B.answer=url=>url.startsWith('/caps') ? CAPS : undefined;
  C=await import('../../app/static/operator/caps.js'); S=await import('../../app/static/operator/settings.js');
  await C.loadCaps(); await settle();
});

test('the recognizer is named, also where there is nothing to choose', async()=>{
  const row=()=>[text('sxModelV'),hidden('sxModelV'),hidden('sxModel'),text('sxModelHelp')];
  assert.deepEqual(row(), ['Soniox v6',false,true,'']);
  Object.assign(CAPS,{soniox_models:['stt-rt-v6','stt-rt-v7']}); await C.loadCaps();       // .env names another to try: a menu
  assert.deepEqual([row().slice(1,3),$('sxModel').options.map(o=>o.value)], [[true,false],['stt-rt-v6','stt-rt-v7']]);
  Object.assign(CAPS,{stt_stream:false}); await C.loadCaps();
  assert.deepEqual(row(), ['Off',false,true,'Add SONIOX_API_KEY to .env']);
  Object.assign(CAPS,{stt_stream:true, soniox_models:['stt-rt-v6']}); await C.loadCaps();
});

test('the Router and Pace say what they are for, or why they are greyed out', ()=>{
  const both=()=>[text('routerHelp'),$('routerBox').disabled,text('paceHelp'),$('pace').disabled];
  const cheap='Faster and cheaper, only doubtful lines go to the model';
  set({}); assert.deepEqual(both(), [cheap,false,'Balanced',false]);
  set({pace:3}); assert.equal(text('paceHelp'),'Long captions, better translation');
  set({router:true},{router:true,marks:true,all_native:true}); assert.deepEqual(both(), [cheap,false,'Always Soniox with the Decision Router',true]);
  set({router:true},{router:true,marks:false}); assert.equal(text('routerHelp'), 'Only doubtful lines go to the model. Sol 6.2 and Terra also mend punctuation');
  set({router:true},{router:true,marks:null}); assert.equal(text('routerHelp'), cheap);                 // .env turned it off: no other would
  set({langs:'en,la',router:true},{router:true,marks:true,model_only:['la']}); assert.deepEqual(both(), [cheap,false,'Only for Latin',false]);
  set({langs:'la'},{router_available:false}); assert.deepEqual(both(), ['Soniox can’t write these languages',true,'Balanced',false]);
  set({model:'none-fast'},{native:true,all_native:true,router_available:false});
  assert.deepEqual(both(), ['Needs a translation model',true,'Always Soniox with none, fast',true]);
});

test('who cuts the captions: Soniox first, and never for a language it does not write', ()=>{
  const cuts=()=>{ const b=$('paceSeg').querySelectorAll('button'), names=x=>b.filter(x).map(e=>e.childNodes[0].textContent);
    return [text('paceV'),names(e=>e.getAttribute('aria-pressed')==='true').join(),names(e=>e.disabled),text('paceHelp')]; };
  set({pace:0},{marks:true}); assert.deepEqual(cuts(), ['Soniox','Soniox',[],'Lowest latency']);
  set({pace:0},{marks:false}); assert.equal(text('paceHelp'), 'Lowest latency');                        // whichever Model it is
  set({pace:1},{marks:false}); assert.deepEqual(cuts(), ['Pronto','Pronto',[],'Short captions']);
  set({pace:0,langs:'en,la'},{marks:true,model_only:['la']}); assert.deepEqual(cuts(), ['Soniox','Soniox',[],'Lowest latency. Pronto for Latin']);
  set({pace:0,langs:'la'},{model_only:['la'],router_available:false}); assert.deepEqual(cuts(), ['Pronto','Pronto',['Soniox'],'Short captions']);
  set({pace:0,langs:'en,la',router:true},{router:true,marks:true,model_only:['la']}); assert.deepEqual(cuts(), ['Pronto','Pronto',['Soniox'],'Only for Latin']);
  // Under the Router it is Soniox, whatever was chosen for later.
  set({pace:3,router:true},{router:true,marks:true,all_native:true}); assert.deepEqual(cuts(), ['Soniox','Soniox',['Soniox','Pronto','Moderato','Lento'],'Always Soniox with the Decision Router']);
});

test('each Pace has its delay with it, and Soniox that of who asks', ()=>{
  const s=()=>$('paceSeg').querySelectorAll('small').map(e=>e.textContent);
  set({pace:0},{marks:true}); assert.deepEqual(s(), ['2.0 / 3.4 s','2.4 / 4.7 s','2.7 / 5.0 s','2.9 / 5.2 s']);
  set({pace:2},{marks:true}); assert.equal(s()[0], '2.0 / 3.4 s');
  set({pace:0,router:true},{router:true,marks:true,all_native:true}); assert.equal(s()[0], '1.9 / 3.3 s');
  set({model:'none-fast'},{native:true,all_native:true,router_available:false}); assert.equal(s()[0], '1.5 / 2.9 s');
});

test('who steps in for the Model is named where somebody does', ()=>{
  set({},{backup:''}); assert.ok(hidden('backupRow'));
  set({pace:0},{backup:'claude-haiku-4-5'}); assert.deepEqual([hidden('backupRow'),text('backupV')], [false,'claude-haiku-4-5']);
});

test('every note is a few words, and no tab says what it is', ()=>{
  set({langs:'en,ro',webAsk:true});
  const long=(notes,n)=>notes.map(s=>s.trim()).filter(s=>s.length>n), of=(root,sel)=>root.querySelectorAll(sel).map(e=>e.textContent);
  const notes=of($('settings'),'.help');
  assert.ok(notes.length>20);
  assert.deepEqual(long(notes,80), []);
  assert.deepEqual($('settings').querySelectorAll('.dsec').map(s=>s.querySelector('h3').children.length), Array(7).fill(0));
  assert.deepEqual(long(['label','div'].flatMap(t=>$('settings').querySelectorAll(t)).map(e=>e.title||''),115), []);
  for(const file of ['lite.html','first-run.html']){
    const page=parse(fs.readFileSync(path.join(ROOT,'app',file),'utf8').replace(/<(script|style)[\s\S]*?<\/\1>/gi,'')).filter(n=>n.querySelectorAll);
    assert.deepEqual(long([...page.flatMap(n=>of(n,'small')),...page.flatMap(n=>of(n,'.k p'))],60), [], file);
  }
});
