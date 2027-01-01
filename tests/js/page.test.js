// The operator page as a whole (app/static/operator/main.js): every module loads, the page
// starts as index.html has it start, and its buttons and keys do what they say.
import {test, before} from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {B, tick, settle, OPERATOR} from './browser.js';

const CAPS={languages:{en:'English', ro:'Romanian'}, target_languages:['en','ro'], heard_languages:['en','ro'],
            tts:true, stt:true, stt_stream:true, tts_providers:[{id:'soniox'}]};
before(async()=>{
  localStorage.setItem('ct_settings',JSON.stringify({rec:false,attendant:true,langs:'ro',autoFlip:false}));
  CAPS.record=true; CAPS.record_on=true;
  CAPS.initial_settings={values:{langs:'en',rec:true,attendant:false,model:'none-fast',ttsProv:'soniox'},
                         menu:{max_targets:5,models:[{id:'none-fast',label:'native',provider:'Soniox'},
                                                    {id:'other',label:'Another model',provider:'Vendor'}],
                               voices:[{id:'soniox',label:'Soniox v2',provider:'soniox'}]},
                         plan:{native:true,all_native:true,models:['none-fast'],targets:['en','ro'],voice:{fit:'late',languages:['en']}}};
  B.answer=url=>url.startsWith('/caps') ? CAPS : undefined;
  await import('../../app/static/operator/main.js');
  await settle(); tick(100); await settle();
});

test('every module is in window.aron', ()=>{
  const files=fs.readdirSync(OPERATOR).filter(f=>f.endsWith('.js') && f!=='main.js').map(f=>path.basename(f,'.js'));
  assert.deepEqual(Object.keys(window.aron).sort(), files.sort());
});

test('it asks the server what it offers, then opens its socket', ()=>{
  const asked=B.fetches.map(f=>f.method+' '+f.url.split('?')[0]);
  for(const u of ['GET /caps', 'GET /session/resume']) assert.ok(asked.includes(u), u);
  assert.equal(asked.some(u=>u==='POST /verse'||u==='POST /record'),false);
  assert.ok(B.fetches.some(c=>c.url==='/caps?view=operator'));
  assert.equal(window.aron.recording.recBox.checked,true);
  assert.deepEqual(B.sockets.map(s=>s.url), ['ws://localhost:5000/ws']);
  assert.deepEqual(window.aron.languages.langs, ['en']);
  const {modelSel}=window.aron.dom;
  assert.deepEqual([...modelSel.options].map(o=>[o.value,o.textContent,o.disabled]),
                   [['none-fast','native',false],['other','Another model',true]]);
  assert.equal(window.aron.voice.ttsProvider(),'soniox');
});

test('Project and Help open their pages', ()=>{
  document.getElementById('project').click();
  document.getElementById('helpBtn').click();
  assert.deepEqual(B.opened.map(a=>a[0]), ['/projector', '/help']);
});

const key=(k,code)=>document.dispatchEvent(new KeyboardEvent('keydown', {key:k, code:code||k, bubbles:true, target:document.body}));
// as a settings snapshot sets it: the switch's own change would also send the setting to the server
const keysOn=on=>{ window.aron.dom.keysBox.checked=on; window.aron.settings.renderKeys(); };
const tips=()=>[document.getElementById('listen').title, window.aron.dom.modeInd.title, document.getElementById('clearWall').title,
                document.getElementById('dlHtml').title].join(' | ');

test('keys: off until Settings turns them on, and no tip names a key that does nothing', ()=>{
  const {mic, listen, dom}=window.aron;
  assert.equal(dom.keysBox.checked, false);
  for(const k of ['2','1','3','h','a','w']) key(k);
  key(' ','Space');
  assert.equal(mic.serviceMode, 'speaking');
  assert.equal(listen.listening, false);
  assert.equal(B.fetches.some(f=>/clear|record|transcript/.test(f.url) && f.method==='POST'), false);
  assert.doesNotMatch(tips(), /\((Space|[123WHA])\)/);
  assert.equal(document.getElementById('keysHelp').textContent, 'May conflict with other software');
});

test('keys: on, 2 mutes the Mic and 1 unmutes it, and the tips name them', ()=>{
  keysOn(true);
  try{
    key('2'); assert.equal(window.aron.mic.serviceMode, 'singing');
    key('1'); assert.equal(window.aron.mic.serviceMode, 'speaking');
    const t=tips();
    for(const k of ['(Space)','(2)','(W).','(H).']) assert.ok(t.includes(k), k+' in '+t);
    assert.match(document.getElementById('keysHelp').textContent, /^Space start/);
  }finally{ keysOn(false); }
  key('2'); assert.equal(window.aron.mic.serviceMode, 'speaking');
  assert.doesNotMatch(tips(), /\((Space|[123WHA])\)/);
});

const socket=()=>B.sockets.filter(w=>w.url.endsWith('/ws')).at(-1);
const commands=()=>socket().sent.map(x=>JSON.parse(x)).filter(m=>m.type==='cmd');
function welcome(epoch){
  socket().up();
  socket().say({type:'welcome',epoch,seq:0,role:'operator'});
  socket().say({type:'snapshot',topic:'settings',seq:0,data:CAPS.initial_settings});
  tick(0);
}

test('initial load is read-only, gates and wall each send one ordered delta and gain stays local',async()=>{
  const {dom, outputs}=window.aron;
  const firstOption=dom.modelSel.options[0];
  welcome('run1');
  assert.equal(dom.modelSel.options[0],firstOption,'the matching snapshot keeps the original menu');
  assert.deepEqual(commands(),[]);
  dom.gainEl.value='6'; dom.gainEl.dispatchEvent(new Event('input'));
  assert.equal(JSON.parse(localStorage.getItem('ct_audio')).gain,'6');
  dom.autoModeBox.checked=true; dom.autoModeBox.dispatchEvent(new Event('change'));
  outputs.wallLines.value='2'; outputs.wallLines.dispatchEvent(new Event('change'));
  assert.deepEqual(commands().map(m=>[m.name,m.args.changes]),[['settings.set',{autoMode:true}]]);
  socket().say({type:'settings.changed',seq:1,data:{changes:{autoMode:true}}});
  socket().say({type:'ack',ok:true,cid:commands()[0].cid});
  await settle();
  assert.deepEqual(commands().slice(1).map(m=>[m.name,m.args.changes]),[['settings.set',{wallLines:'2'}]]);
  socket().say({type:'settings.changed',seq:2,data:{changes:{wallLines:2}}});
  socket().say({type:'ack',ok:true,cid:commands()[1].cid});
  await settle();
  assert.equal(dom.$('pendingTargets').hidden,true);
});

test('a disconnected operator keeps an unsent choice through a new settings snapshot',async()=>{
  const {dom,settings}=window.aron;
  socket().drop();
  dom.autoPrayerBox.checked=true; dom.autoPrayerBox.dispatchEvent(new Event('change'));
  assert.equal(dom.$('pendingTargets').hidden,false);
  tick(250);
  CAPS.initial_settings.values.autoPrayer=false;
  welcome('run2');
  assert.equal(dom.autoPrayerBox.checked,true);
  assert.deepEqual(commands().map(m=>m.args.changes),[{autoPrayer:true}]);
  socket().say({type:'ack',ok:false,cid:commands()[0].cid,error:'refused'});
  await settle();
  assert.equal(dom.autoPrayerBox.checked,false);
  assert.deepEqual(settings.setTodo,{});
  assert.equal(dom.$('pendingTargets').hidden,true);
});

test('after an engine restart, wait for its record count before sending the tail',async()=>{
  const {record,chan:{chan}}=window.aron;
  const session='session-2026-12-16_12-00-00';
  record.adoptSession({session,client:chan.client,started:1234});
  record.J.rows=Array.from({length:123},(_,i)=>({n:i+1,src:'Text'}));
  socket().drop(); tick(250); welcome('run3');
  assert.ok(record.needsRecovery());
  await assert.rejects(record.recoverSession(),/snapshot/);
  socket().say({type:'snapshot',topic:'transcript',seq:0,data:{state:{listening:false},recovery:{id:session,rows:120}}});
  const done=record.recoverSession();
  for(const [index,offset,count] of [[0,20,100],[1,120,3]]){
    const m=commands()[index];
    assert.deepEqual([m.name,m.args.id,m.args.offset,m.args.rows.length],['record.recover',session,offset,count]);
    socket().say({type:'ack',ok:true,cid:m.cid});
    await settle();
  }
  await done;
  assert.equal(record.needsRecovery(),false);
});

test('changes made while waiting for an acknowledgement retain the newest edit',async()=>{
  const {outputs:{wallLines},settings}=window.aron;
  const change=v=>{ wallLines.value=v; wallLines.dispatchEvent(new Event('change')); };
  const accepted=(seq,value)=>socket().say({type:'settings.changed',seq,data:{changes:{wallLines:value}}});
  change('3');
  const first=commands().at(-1);
  assert.deepEqual(first.args.changes,{wallLines:'3'});
  accepted(1,3);
  change('2');
  accepted(2,1);    // another page changed it before this one received its acknowledgement
  socket().say({type:'ack',ok:true,cid:first.cid});
  await settle();
  const last=commands().at(-1);
  assert.deepEqual(last.args.changes,{wallLines:'2'});
  assert.equal(wallLines.value,'2');
  accepted(3,2);
  socket().say({type:'ack',ok:true,cid:last.cid});
  await settle();
  assert.equal(settings.setSrv.wallLines,2);
  assert.deepEqual(settings.setTodo,{});
});

test('Typing is a slider: every rate from 2 to 20 words a second, a few faster ones, and the whole sentence at once',async()=>{
  const {outputs,dom,settings}=window.aron, {wallWps,setWallRate,wallRate,RATES}=outputs, said=()=>dom.$('wallWpsV').textContent;
  assert.deepEqual([+wallWps.min,+wallWps.max,RATES[+wallWps.getAttribute('value')]],[0,RATES.length-1,8]);      // as index.html has it
  let seq=3; const sent=()=>commands().filter(m=>'wallWps' in (m.args?.changes||{}));
  const drag=async v=>{ wallWps.value=v; wallWps.dispatchEvent(new Event('input')); const m=sent().at(-1);
    socket().say({type:'settings.changed',seq:++seq,data:{changes:{wallWps:+m.args.changes.wallWps}}}); socket().say({type:'ack',ok:true,cid:m.cid}); await settle(); return m.args.changes.wallWps; };
  assert.equal(await drag(String(RATES.indexOf(13))),'13'); assert.equal(said(),'13 words/s');
  assert.match(dom.$('wallInfo').textContent,/, 13 words\/s$/);
  assert.equal(await drag(wallWps.max),'0'); assert.equal(said(),'sentence at once');           // its end, which the server knows as 0
  assert.equal(wallWps.value,wallWps.max); assert.deepEqual(settings.setTodo,{});
  // what older versions saved: their menu had 3 to 10, 20, 40 and the sentence at once
  for(const [saved,at,reads] of [...[3,5,6,7,8,9,10,20,40].map(n=>[n,n,n+' words/s']),[0,0,'sentence at once'],[1000,40,'40 words/s'],[1,2,'2 words/s'],[23,24,'24 words/s']]){
    const n=sent().length; socket().say({type:'settings.changed',seq:++seq,data:{changes:{wallWps:saved}}}); await settle();
    assert.deepEqual([RATES[+wallWps.value],said()],[at,reads],'saved '+saved); assert.equal(sent().length,n,'nothing is sent back');
  }
  setWallRate(8); setWallRate(null); assert.equal(wallRate(),'8');
});

test('a background model list updates available choices without changing the selected model',()=>{
  const {dom:{modelSel},settings}=window.aron;
  const before=commands().length, selected=modelSel.value;
  const menu={...settings.menu,models:[...settings.menu.models,{id:'grok-new',label:'Grok',provider:'xAI'}]};
  const plan={...settings.plan,models:[...settings.plan.models,'grok-new']};
  socket().say({type:'settings.changed',seq:19,data:{changes:{},menu,plan}});
  assert.equal(modelSel.value,selected);
  assert.equal([...modelSel.options].find(o=>o.value==='grok-new').disabled,false);
  assert.equal(commands().length,before);
});

test('keys: on, a number just after a lone Scroll Lock or Ctrl is a KVM switch\'s', ()=>{
  keysOn(true);
  try{
    for(const lead of ['ScrollLock','Control']){
      key(lead); key(lead); key('2');
      assert.equal(window.aron.mic.serviceMode, 'speaking', lead);
    }
    tick(2100);
    key('2'); assert.equal(window.aron.mic.serviceMode, 'singing');
    key('1'); assert.equal(window.aron.mic.serviceMode, 'speaking');
  }finally{ keysOn(false); }
});

test('keys: the switch is a setting like the others', async()=>{
  const {keysBox}=window.aron.dom, n=commands().length;
  keysBox.checked=true; keysBox.dispatchEvent(new Event('change'));
  await settle();
  try{ assert.deepEqual(commands().slice(n).map(m=>[m.name,m.args.changes]), [['settings.set',{keys:true}]]); }
  finally{ keysBox.checked=false; window.aron.settings.renderKeys(); }
});
