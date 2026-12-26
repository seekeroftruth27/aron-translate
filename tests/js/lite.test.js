// Áron Lite's page as a whole (app/lite.html, app/static/lite): what it shows of the server's
// transcript, settings and Mic, and what its few controls send.
import {test, before, beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {B, device, plugged, tick, settle, ROOT, loadMarkup, parse} from './browser.js';

const PAGE=path.join(ROOT,'app','lite.html'), LITE=path.join(ROOT,'app','static','lite');
const SETTINGS={values:{langs:'en,ro',autoMode:true,autoPrayer:false,tts:false,ttsProv:'soniox',sxVoice:'maya',elVoice:'',wallLines:3,
                        webText:[],webSpeech:[],model:'gpt-6.1-terra'},
                menu:{models:[],languages:['en','ro','hu','de'],voices:[{provider:'soniox'}]}, plan:{router:true,voice:{languages:['en','ro'],delay_s:9}}};
const CAPS={lite:true, version:'9.9', languages:{en:'English',ro:'Romanian',hu:'Hungarian',de:'German'}, tts:true, stt_stream:true, record:true,
            soniox_model:'stt-rt-v6', publish:true, projector_lines:3, router_model:'gpt-6-luna', join_judge:'on', join_model:'gpt-6.2-sol', lan_url:'',
            initial_settings:SETTINGS};
const VOICES={voices:[{name:'Maya',voice_id:'maya',gender:'female'},{name:'Noah',voice_id:'noah',gender:'male'},{name:'Ours',voice_id:'c1',cloned:true}],
              default:{voice_id:'maya',name:'Maya'}};
const $=id=>document.getElementById(id), text=id=>$(id).textContent, hid=id=>$(id).hidden===true;
let A, seq=0, resume;
const sock=()=>B.sockets.filter(s=>s.url.endsWith('/ws')).at(-1), stream=()=>B.sockets.filter(s=>s.url.endsWith('/stt-stream')).at(-1);
const ev=(type,data)=>sock().say({type,seq:++seq,at:1,data}), snap=(topic,data)=>sock().say({type:'snapshot',topic,seq:++seq,data});
let read=0;
/** The commands sent since the last look, as [name, args]; each is answered: ok, or `no`. The Mic
    tells every page whose it is before it answers (aron/mic.py). */
async function sent(no){
  const cmds=sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd'), fresh=cmds.slice(read); read=cmds.length;
  for(const m of fresh){
    if(!no && m.name==='listen.start'){ const {mode='speaking',by='operator',manual=false}=m.args.mic||{}; mic({mode,by,manual}); }
    if(!no && m.name==='listen.stop') mic({page:null});
    sock().say(no?{type:'ack',cid:m.cid,ok:false,error:no}:{type:'ack',cid:m.cid,ok:true});
  }
  await settle();
  return fresh.filter(m=>m.name!=='record.browser').map(m=>[m.name,m.args]);
}
const pick=(id,v)=>{ $(id).value=v; $(id).dispatchEvent(new Event('change',{bubbles:true})); };
const MIC={page:null,mode:'speaking',by:'operator',manual:false,gates:{music:true,prayer:false},hears:'',nudge:false,held_back:false,deaf:[]};
const mic=m=>ev('mic.changed',{...MIC,page:A.chan.chan.client,...m});
const seg=()=>['auto','on','muted'].filter(v=>$('micSeg').querySelector('[data-v="'+v+'"]').getAttribute('aria-pressed')==='true').join();
const press=v=>$('micSeg').querySelector('[data-v="'+v+'"]').click();
const S='session-2026-12-24_10-00-00';
const STATE={listening:false,session:S,client:null,audio:false,direction:'',applied:['en','ro'],pending:false,stream:{state:'',text:''}};
const state=s=>ev('transcript.state',{...STATE,...s});
/** Start pressed, and the server has it: this page listens. */
async function start(o={}){
  $('listen').click(); await settle(20);
  stream().up(); stream().say({engine:true});
  state({listening:true,audio:true,client:A.chan.chan.client,direction:'ro',started:Date.now(),...o});
}
/** Time goes by, and the server is there all the while. */
const pass=ms=>{ for(;ms>0;ms-=10000){ tick(Math.min(ms,10000)); sock().say({type:'ping'}); } };
const list=()=>$('transcript').children.map(r=>[...r.children].map(e=>[e.className,e.textContent].join('|')));

before(async()=>{
  loadMarkup(PAGE);
  B.answer=url=>url.startsWith('/caps')?CAPS:url.startsWith('/session/resume')?resume:url.startsWith('/voices')?VOICES:undefined;
  await import('../../app/static/lite/main.js');
  await settle(20); A=window.aron;
  sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq:0,role:'operator'});
  snap('settings',SETTINGS); snap('mic',MIC); snap('transcript',{state:STATE,from:1,rows:[],live:null,held:{}});
  tick(0); await settle();
});
beforeEach(async()=>{
  if(A.capture.listening) $('listen').click();
  state({}); ev('settings.changed',{changes:SETTINGS.values}); mic({page:null}); press('auto');
  await sent(); mic({page:null}); A.captions.fresh(); A.dom.say(''); A.dom.tip(''); await sent();
});

test('every module is in window.aron, and every element they ask for is on the page', ()=>{
  const files=fs.readdirSync(LITE).filter(f=>f.endsWith('.js') && f!=='main.js' && f!=='first-run.js').map(f=>path.basename(f,'.js'));
  assert.ok(files.every(f=>f in A), files.join());
  const ids=new Set([...fs.readFileSync(PAGE,'utf8').matchAll(/\sid="([^"]+)"/g)].map(m=>m[1])), used=new Set(['healthPill','healthDot','healthTxt','healthN','healthPanel']);
  for(const f of files.concat('main')) for(const m of fs.readFileSync(path.join(LITE,f+'.js'),'utf8').matchAll(/\$\('([\w-]+)'\)/g)) used.add(m[1]);
  assert.deepEqual([...used].filter(x=>!ids.has(x)), []);
});

test('it opens as the server has it, and changes nothing', ()=>{
  assert.equal(sock().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd' && m.name!=='record.browser' && m.name!=='listen.stop' && m.name!=='mic.auto').length, 0);
  assert.deepEqual([text('listenTxt'),$('listen').disabled,$('tongueA').querySelector('.nm').textContent,$('tongueB').querySelector('.nm').textContent],
                   ['Start',false,'English','Romanian']);
  assert.deepEqual([...$('langA').options].map(o=>o.textContent), ['English','German','Hungarian','Romanian']);
  assert.deepEqual([$('langA').value,$('langB').value,$('autoMode').checked,$('autoPrayer').checked,text('voiceState')], ['en','ro',true,false,'Off']);
  assert.deepEqual([...$('about').children].map(li=>li.textContent),
    ['Speech-to-text: Soniox v6','Translation: Soniox, doubtful lines by GPT-6.1 Terra','Checks: GPT-6 Luna, and GPT-6.2 Sol for punctuation','Version: 9.9']);
  assert.equal(text('voiceLag'), '9');
});

test('the microphones are listed by name once the browser lets the page use one: the first look asks', async()=>{
  const look=async()=>{ $('device').dispatchEvent(new Event('mousedown',{bubbles:true})); await settle(); };
  try{
    B.openMic=async()=>{ throw Object.assign(new Error('Permission denied'),{name:'NotAllowedError'}); };
    await look();
    assert.match(text('tip'), /does not let this page use a microphone: Permission denied/);
    B.openMic=null; B.devices=[device('input','default','Default - Desk'),device('input','desk','Desk'),device('input','usb','USB')];
    await look();
    assert.deepEqual([...$('device').options].map(o=>o.textContent), ['Default microphone','Desk','USB']);
    assert.equal(B.mics.at(-1).stopped, true);                   // it was only to ask
  }finally{ B.openMic=null; await plugged(null); }
});

test('the languages: another one, and the other half’s, which changes places with it', async()=>{
  pick('langB','hu');
  assert.deepEqual(await sent(), [['settings.set',{changes:{langs:'en,hu'}}]]);
  pick('langA','ro');
  assert.deepEqual(await sent(), [['settings.set',{changes:{langs:'ro,en'}}]]);
});

test('a choice the server refuses goes back to what it holds', async()=>{
  pick('langA','de');
  await sent('langs: two different languages');
  assert.equal($('langA').value,'en');
  $('autoMode').click(); await sent('no');
  assert.equal($('autoMode').checked,true);
});

test('Start: the gates begin again, the clock runs and the spoken language is marked', async()=>{
  await start();
  assert.deepEqual(await sent(), [['listen.start',{t:B.t}]]);
  pass(65000);
  assert.deepEqual([text('listenTxt'),hid('onAir'),text('liveClock')], ['Stop',false,'1:05']);
  assert.deepEqual([$('tongueB').classList.contains('spoken'),$('tongueB').querySelector('.say').textContent,$('tongueA').querySelector('.say').textContent],
                   [true,'being spoken','on the screen']);
  $('listen').click();
  assert.deepEqual((await sent()).map(c=>c[0]), ['listen.stop']);
  assert.equal(text('listenTxt'),'Start');
});

test('On pressed before Start stays On', async()=>{
  press('on'); mic({page:null,manual:true}); await sent();
  await start();
  const [[name,args]]=await sent();
  assert.deepEqual([name,args.mic.mode,args.mic.manual], ['listen.start','speaking',true]);
});

test('the three buttons, and the line that says why it is muted', async()=>{
  await start(); mic({}); await sent();
  assert.deepEqual([seg(),text('heardTxt')], ['auto','Listening.']);
  mic({hears:'music'}); assert.equal(text('heardTxt'),'Music. It is muted if it goes on.');
  mic({mode:'singing',by:'music',hears:'music'});
  assert.deepEqual([seg(),text('heardTxt'),$('heard').classList.contains('held')], ['auto','Muted for the music. Speech brings it back.',true]);
  press('on');
  assert.deepEqual([seg(),A.mic.held()], ['on',false]);
  assert.deepEqual((await sent()).map(([n,a])=>[n,a.mode]), [['mic.set','speaking']]);
  mic({manual:true,hears:'music'});
  assert.match(text('heardTxt'), /^Music, and the microphone stays on/);
  press('muted');
  assert.equal(A.mic.held(),true);                               // at once: nothing goes until the server has it
  await sent(); mic({mode:'singing',manual:true});
  assert.deepEqual([seg(),A.mic.held(),text('heardTxt')], ['muted',false,'Muted until you choose Auto or On.']);
  mic({mode:'singing',manual:true,held_back:true});
  assert.equal(text('heardTxt'),'Someone is speaking, and the microphone is muted.');
  mic({deaf:['music']});
  assert.match(text('heardTxt'), /cannot tell music from speech/);
});

test('without its gates there is no Auto: On and Muted', async()=>{
  mic({page:null,gates:{music:false,prayer:false}});
  assert.equal($('micSeg').querySelector('[data-v="auto"]').hidden,true);
  assert.equal(seg(),'on');
  press('muted'); await sent(); mic({page:null,mode:'singing',gates:{music:false,prayer:false}});
  assert.deepEqual([seg(),text('heardTxt')], ['muted','Muted. Choose On to have it heard.']);
  mic({page:null}); press('on'); await sent();
});

test('a row: its words as they come, its translation, and a join set right', async()=>{
  await start();
  ev('transcript.row',{row:{n:1,seq:1},here:true});
  ev('transcript.live',{seq:1,text:'Și Petru ',tail:'spun'});
  assert.deepEqual(list(), [['lg|','tr wait|','or|Și Petru spun']]);
  ev('transcript.row',{row:{n:1,seq:1,src:'Și Petru spunea:',src_lang:'ro'},here:true});
  ev('transcript.caption',{cap:1,kind:'final',n:1,lang:'en',text:'And Peter said.',by:'Soniox'});
  ev('transcript.row',{row:{n:2,seq:2,src:'Amin.',src_lang:'ro'},here:true});
  ev('transcript.held',{seq:2,note:'(not one of the languages)'});
  ev('transcript.caption',{cap:1,kind:'fix',n:1,lang:'en',text:'And Peter said'});
  assert.deepEqual(list(), [['lg|','tr note|(not one of the languages)','or|Amin.'],['lg a|en','tr|And Peter said','or|Și Petru spunea:']]);
  assert.equal(hid('empty'),true);
});

test('a guest’s own language: both of the two are written, in the page’s order, and the screen shows the first', async()=>{
  await start({direction:'hu'});
  assert.match(text('heardTxt'), /^Hungarian is being spoken: the screen shows English\./);
  assert.deepEqual(['tongueA','tongueB'].map(id=>$(id).querySelector('.say').textContent), ['on the screen','română']);
  ev('transcript.row',{row:{n:1,seq:1,src:'Ámen.',src_lang:'hu'},here:true});
  ev('transcript.caption',{cap:1,kind:'final',n:1,lang:'ro',band:1,text:'Amin.'});
  ev('transcript.caption',{cap:1,kind:'final',n:1,lang:'en',band:0,text:'Amen.'});
  const both=['lg a|en','tr|Amen.','lg b|ro','tr|Amin.','or|Ámen.'];
  assert.deepEqual(list(), [both]);
  // and so it is again when the page is told the whole of it
  snap('transcript',{state:{...STATE,listening:true},from:1,rows:[{n:1,seq:1,src:'Ámen.',tgt:'Amen.',lang:'en',more:{ro:{tgt:'Amin.'}},_rev:9}],live:null,held:{}});
  assert.deepEqual(list(), [both]);
});

test('a row that was being spoken when it stopped, and has no words, is not shown again', async()=>{
  await start();
  const rows=[{n:1,seq:1,src:'Unu.',src_lang:'ro',tgt:'One.',lang:'en',_rev:20},{n:2,seq:2,_rev:20}];
  snap('transcript',{state:{...STATE,listening:true},from:1,rows,live:{seq:2,text:'Doi',tail:''},held:{}});
  assert.deepEqual(list(), [['lg|','tr wait|','or|Doi'],['lg a|en','tr|One.','or|Unu.']]);
  snap('transcript',{state:{...STATE,listening:true},from:1,rows,live:null,held:{}});
  assert.deepEqual(list(), [['lg a|en','tr|One.','or|Unu.']]);
});

test('Clear empties the list, once the server has', async()=>{
  await start(); ev('transcript.row',{row:{n:1,seq:1,src:'Amin.'},here:true}); await sent();
  $('clear').click(); await sent('busy');
  assert.deepEqual([list().length,hid('tip'),text('tip')], [1,false,'Not cleared: busy.']);
  $('clear').click();
  assert.deepEqual(await sent(), [['transcript.clear',{}]]);
  assert.deepEqual([list().length,hid('empty'),A.record.J.rows.length], [0,false,1]);
  pass(12001); assert.equal(hid('tip'),true);
});

test('a Start soon after Stop goes on with the service; one much later is the next', async()=>{
  await start(); $('listen').click(); state({});
  pass(5*60000); await start();
  assert.equal(JSON.parse(stream().sent[0]).session,S);
  $('listen').click(); state({}); await sent();
  pass(21*60000); $('listen').click(); await settle(20); stream().up();
  assert.equal(JSON.parse(stream().sent[0]).session,undefined);
  assert.deepEqual((await sent())[0], ['session.new',{id:S}]);
});

test('Start long after Stop takes over another window’s service, and does not empty it', async()=>{
  await start(); $('listen').click(); state({}); await sent();
  pass(21*60000); state({listening:true,audio:true,client:'another'});
  $('listen').click(); await settle(20); stream().up();
  assert.equal((await sent()).some(c=>c[0]==='session.new'), false);
  assert.equal(JSON.parse(stream().sent[0]).session, S);
});

test('a service still listened for when the page is opened again goes on, but not one stopped here', async()=>{
  const go=async id=>{ A.record.J.id=id; A.record.J.started=1; state({listening:true,session:id}); for(let i=0;i<18;i++){ await settle(); pass(500); } await settle(); };
  await start(); $('listen').click();                             // stopped, and the server has not heard
  await go(S); assert.equal(A.capture.listening, false);
  assert.deepEqual([text('listenTxt'),hid('onAir')], ['Start',true]);
  await go('session-2026-12-24_18-00-00'); assert.equal(A.capture.listening, true);
});

test('the microphone and the voice’s output are unplugged: the page says so where they are', async()=>{
  const usb=device('input','usb','USB'), hall=device('output','hall','Hall'), desk=device('input','desk','Desk');
  try{
    await plugged([desk,usb,hall]); pick('device','usb'); pick('ttsOut','hall'); await settle();
    ev('settings.changed',{changes:{tts:true}});
    await start(); mic({}); await sent();
    assert.deepEqual([text('heardTxt'),text('voiceState')], ['Listening.','On']);
    await plugged([desk]);
    assert.deepEqual([text('heardTxt'),text('voiceState'),$('heard').classList.contains('held')], ['The microphone is not plugged in.','Not plugged in',true]);
    assert.match(text('healthPanel')+$('healthPill').title, /The microphone is not plugged in: USB/);
    await plugged([desk,usb,hall]);
    assert.deepEqual([text('heardTxt'),text('voiceState')], ['Listening.','On']);
  }finally{ pick('device',''); pick('ttsOut',''); await plugged(null); }
});

test('a service that stopped by itself says so, and the line stays until the next', async()=>{
  await start();
  state({listening:false,stopped:'flat',client:A.chan.chan.client});
  assert.deepEqual([A.capture.listening,text('status')], [false,'Stopped by itself after 20 minutes without a sound. Press Start to go on.']);
  await start(); assert.equal(hid('status'),true);
});

test('the voice: its button, whose window plays it, and what it is reading', async()=>{
  $('voiceBtn').click();
  assert.deepEqual(await sent(), [['settings.set',{changes:{tts:true}}]]);
  assert.match(text('tip'), /headphones/);
  ev('settings.changed',{changes:{tts:true}}); assert.equal(text('voiceState'),'On');
  const waiting=()=>A.player.AUQ.held.size;
  await start();
  ev('transcript.row',{row:{n:1,seq:1,src:'Amin.'},here:true});
  ev('transcript.caption',{cap:1,kind:'final',n:1,lang:'en',text:'Amen.',voice:'v1'});
  assert.equal(waiting(),1);
  assert.equal([...A.player.AUQ.held.values()][0].el, $('transcript').querySelector('.tr'));
  $('listen').click(); await sent(); A.player.resetAudioTickets();
  state({listening:true,audio:true,client:'another'});           // another window listens: that one speaks
  ev('transcript.caption',{cap:2,kind:'final',n:1,lang:'en',text:'Amen.',voice:'v2'});
  assert.equal(waiting(),0);
  assert.equal(A.health.issues()[0].key,'watching');
});

test('who speaks: the services’ own voices, none of the church’s clones', async()=>{
  $('setBtn').click(); await settle();
  assert.deepEqual([...$('voicePick').options].map(o=>o.textContent), ['Maya','Noah']);
  assert.equal($('voicePick').value,'soniox|maya');
  pick('voicePick','soniox|noah');
  assert.deepEqual(await sent(), [['settings.set',{changes:{ttsProv:'soniox',sxVoice:'noah'}}]]);
});

test('Listen says the greeting in both languages, and once where the voice has only one', async()=>{
  const was=B.answer, asked=[];
  for(const [say,plays] of [[l=>l,2],[()=>'en',1]]){
    B.audio=[]; asked.length=0;
    B.answer=(url,o)=>{ if(!url.startsWith('/speak')) return was(url,o); const q=JSON.parse(o.body); asked.push(q.target_lang); return {audio:'AAAA',mime:'audio/mpeg',language:say(q.target_lang)}; };
    $('voiceTest').click();
    for(let i=0;i<4;i++){ await settle(); (B.audio||[]).at(-1)?.onended?.(); }
    assert.deepEqual([asked,B.audio.length,$('voiceTest').disabled], [['en','ro'],plays,false]);
  }
  B.answer=was;
});

test('the website is one switch for both languages, and its voice needs its captions', async()=>{
  assert.deepEqual([hid('webSec'),$('webSpeech').disabled], [false,true]);
  $('webText').click();
  assert.deepEqual(await sent(), [['settings.set',{changes:{webText:['en','ro']}}]]);
  ev('settings.changed',{changes:{webText:['en','ro']}});
  assert.deepEqual([$('webText').checked,$('webSpeech').disabled], [true,false]);
});

test('the lines on the screen', async()=>{
  const lines=()=>[...$('linesSeg').children].map(b=>b.textContent+(b.getAttribute('aria-pressed')==='true'?' *':''));
  assert.deepEqual(lines(), ['3 lines *','2 lines, larger']);
  $('linesSeg').children[1].click();
  assert.deepEqual(await sent(), [['settings.set',{changes:{wallLines:2}}]]);
  ev('settings.changed',{changes:{wallLines:2}});
  assert.deepEqual(lines(), ['3 lines','2 lines, larger *']);
});

test('Screen: on the second display where the browser allows it, else a window; held back, it says so', async()=>{
  B.opened.length=0;
  globalThis.screen={isExtended:false};
  $('screenBtn').click(); await settle();
  const main={isPrimary:true}, wall={isPrimary:false,availLeft:1920,availTop:0,availWidth:1280,availHeight:720};
  globalThis.screen={isExtended:true}; globalThis.getScreenDetails=async()=>({currentScreen:main,screens:[main,wall]});
  $('screenBtn').click(); await settle();
  assert.deepEqual(B.opened, [['/projector','aronProjector','width=1280,height=400'],
                              ['/projector','aronProjector','popup,left=1920,top=0,width=1280,height=720,fullscreen']]);
  assert.match(text('tip'), /held the window back/);
  ev('status.outputs',{projectors:1}); assert.equal(text('screenState'),'Showing');
  ev('status.outputs',{projectors:0}); assert.equal(text('screenState'),'Open it');
});

test('Screen while it is on: said, brought to the front, or opened anew at a second press', async()=>{
  const press=async()=>{ $('screenBtn').click(); await settle(); return B.opened.length; };
  delete globalThis.getScreenDetails; globalThis.screen={isExtended:false};
  let front=0; const wall={closed:false,innerHeight:400,screen:{height:1080},document:{},focus(){ front++; }};
  B.opened.length=0; B.window=wall;
  try{
    assert.equal(await press(),1);                                // not on yet: opened
    ev('status.outputs',{projectors:1}); pass(13000);
    assert.deepEqual([await press(),front], [1,1]);               // a window in a corner: brought to the front
    wall.innerHeight=1080;
    assert.deepEqual([await press(),front], [1,1]);               // it fills its screen: left alone
    assert.match(text('tip'), /is on already.*press Screen once more/);
    assert.equal(await press(),2);
    pass(13000); assert.equal(await press(),2);                   // and later it is a first press again
  }finally{ B.window=null; ev('status.outputs',{projectors:0}); }
});

test('a service still here when the page is opened again', async()=>{
  resume={id:S,started:Date.now()-60000,cleared_rows:1,rows:[{n:1,seq:1,src:'Unu.',tgt:'One.',lang:'en'},{n:2,seq:2,src:'Doi.',tgt:'Two.',lang:'en'}]};
  await A.captions.resume();
  assert.match(text('resume'), /is still here\. Start carries on with it/);
  assert.deepEqual(list(), [['lg a|en','tr|Two.','or|Doi.']]);        // what Clear took away stays away
  $('fresh').click();
  assert.deepEqual([list().length,hid('resume'),await sent()], [0,true,[['session.new',{id:S}]]]);
  resume=undefined;
});

test('the link to the server lost: the light says so, and only once it had one', async()=>{
  sock().drop();
  assert.equal(A.health.issues()[0].key,'link');
  tick(300); sock().up(); sock().say({type:'welcome',protocol:1,epoch:'e1',seq,role:'operator'}); read=0;
  assert.equal(A.health.issues().some(i=>i.key==='link'),false);
});

test('the markup is well formed, and its scripts are files: the page’s policy runs no others', ()=>{
  const html=fs.readFileSync(PAGE,'utf8');
  assert.equal(/<script(?![^>]*\ssrc=)/.test(html)||/\son\w+="/.test(html), false);
  const ids=[...html.matchAll(/\sid="([^"]+)"/g)].map(m=>m[1]);
  assert.equal(new Set(ids).size,ids.length);
  assert.ok(parse(html).length);
});
