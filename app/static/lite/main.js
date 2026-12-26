// Áron Lite's page starts here (app/lite.html): Start and Stop, the two languages, the screen, and
// the sheets. The engine is the full version's, and so is what the two pages share (static/shared).
//
// window.aron holds each module by name, for the bench and the browser's console.
import * as dom from './dom.js';
import * as settings from './settings.js';
import * as captions from './captions.js';
import * as devices from './devices.js';
import * as mic from './mic.js';
import * as voice from './voice.js';
import * as status from './status.js';
import * as chan from '../shared/chan.js';
import * as capture from '../shared/capture.js';
import * as health from '../shared/health.js';
import * as player from '../shared/player.js';
import * as record from '../shared/record.js';
import {page as devicesPage} from '../shared/devices.js';

window.aron={dom, settings, captions, devices, mic, voice, status, chan, capture, health, player, record};
const {$, el, say, saying, tip}=dom, {log, J}=record, {nameOf, pair, set}=settings;

// ---- Start and Stop -------------------------------------------------------------------------
const NO_KEY='Áron needs a Soniox key to hear anything. Close it, start it again, and it asks for one.';
const NO_CAPTIONS='No captions';                 // how the capture's own messages begin
const NEXT_MS=20*60000;                          // this long after Stop, Start is the next service (as aron/record.py has it)
let ended=0;
async function start(){
  if(settings.caps.stt_stream===false) return say(NO_KEY);
  if(ended && Date.now()-ended>NEXT_MS && !captions.here?.listening) captions.fresh();      // not another window's service, which this one takes over
  say(''); captions.resumed();
  return capture.start();
}
Object.assign(capture.page,{
  device:()=>$('device').value, db:()=>+$('gain').value, held:mic.held, about:()=>pair().join(' + '),
  opened:devices.refreshDevices, back:id=>devices.mics.back(id),
  began(){ ended=0; player.resetAudioTickets(); mic.started(); live(); },
  ended(why){ ended=Date.now(); if(why==='taken') player.hush(); mic.stopped(); $('level').style.width='0%'; say(''); live(); },
  level(rms){
    const p=capture.meter(rms), bar=$('level').style;
    bar.width=(p*100).toFixed(0)+'%';
    bar.background=!mic.open()?'var(--meter-gated)':p>0.15?'var(--meter-on)':'var(--meter-off)';
  },
  light(state,text){ $('streamDot').className='dot '+(state||'live'); $('streamDot').title=text; },
  say(text){ if(text || saying().startsWith(NO_CAPTIONS)) say(text); },
});
record.page.devices=devices.devices;
devicesPage.filled=()=>{ mic.render(); voice.render(); };
// By hand: with another window or another Áron listening, ask first. A page that takes its own
// service up again does not.
$('listen').addEventListener('click',()=>{
  if(capture.listening) return capture.stop();
  const s=captions.here, other=health.otherListening();
  const window_=s && s.listening && s.audio && s.client!==chan.chan.client;
  if((window_||other) && !confirm((window_?'Áron is already listening in another window of this computer.':other+'.')
      +'\n\nStart here too? '+(window_?'That window will stop, and this one takes over.'
                                      :'Two at once can put two voices in the room.'))) return;
  return start();
});

// The button, the clock and the two languages say what is going on, here or in another window. What
// the server said last counts while it is there, but a service stopped here while it was not is over.
const elsewhere=s=>chan.chan.live && s.listening && (s.audio || s.session!==capture.stopped);
let since=0;
function live(){
  const on=capture.listening, s=captions.here||{};
  since=on||elsewhere(s) ? s.started||since||Date.now() : 0;
  $('listen').classList.toggle('on',on); $('listenTxt').textContent=on?'Stop':'Start';
  $('onAir').hidden=!since; clock(); languages(); mic.render();
}
function clock(){
  if(!since) return;
  const t=Math.max(0,Math.floor((Date.now()-since)/1000)), two=v=>String(v).padStart(2,'0');
  $('liveClock').textContent=(t>=3600?Math.floor(t/3600)+':'+two(Math.floor(t/60)%60):Math.floor(t/60))+':'+two(t%60);
}
setInterval(clock,1000);
chan.chan.on('state',live);

const STOPPED={idle:'after 3 hours with nothing said', flat:'after 20 minutes without a sound'};
captions.onState(s=>{
  live(); rejoin(s);
  if(s.listening && s.audio && s.client!==chan.chan.client && !capture.listening){
    health.clearLocal('taken');
    health.localIssue('watching','warn','This window is watching: the service runs in another one',
      'The captions show here too. The microphone and the voice are in the other window. Close this one if it is not needed.');
  }else health.clearLocal('watching');
  if(!s.session || s.session!==J.id || !capture.engineSocket()) return;
  const st=s.stream||{};
  if(st.state==='reconnecting') say(NO_CAPTIONS+': '+st.text.replace(/^Captions have stopped: /,''));
  else if(saying().startsWith(NO_CAPTIONS)) say('');
  $('streamDot').className='dot '+(st.state||'live');
  if(!s.listening && STOPPED[s.stopped] && capture.listening){
    capture.stop();
    say('Stopped by itself '+STOPPED[s.stopped]+'. Press Start to go on.');
  }
});
// The server still listens to a service whose page was closed or loaded again: this one goes on with
// it. Not with one that was stopped here while the link to the server was down.
let joining=false;
async function rejoin(s){
  if(joining || capture.listening || !s || !s.listening || s.audio || !s.session || !settings.caps.stt_stream) return;
  joining=true;
  try{
    await capture.myTurn();
    if(!J.started) await captions.resume();
    const now=captions.here;
    if(J.id===now.session && J.id!==capture.stopped && !capture.listening && now.listening && !now.audio) await start();
  }finally{ joining=false; }
}

// ---- the two languages ------------------------------------------------------------------------
const halves=[[$('tongueA'),$('langA')],[$('tongueB'),$('langB')]];
// A language's name in itself, under its English one: whoever speaks it finds it.
function ownName(code){
  try{ const n=new Intl.DisplayNames([code],{type:'language'}).of(code); return n && n.toLowerCase()!==nameOf(code).toLowerCase() && n!==code?n:''; }
  catch{ return ''; }
}
function languages(){
  const s=captions.here||{}, on=s.listening && (capture.listening || elsewhere(s)), now=on && s.applied?.length===2 ? s.applied : pair();
  const waiting=on && s.pending && now.join()!==pair().join();
  const third=on && !waiting && s.direction && !now.includes(s.direction), shown=now.find(c=>c!==s.direction);      // one at a time, as aron/service.py turn()
  mic.sayAside(third?nameOf(s.direction)+' is being spoken: the screen shows '+nameOf(shown)+'. If it should be one of the two, choose it above.':'');
  halves.forEach(([half],i)=>{
    const code=pair()[i], spoken=!!on && !waiting && s.direction===code;
    half.querySelector('.nm').textContent=nameOf(code);
    half.classList.toggle('spoken',spoken);
    half.querySelector('.say').textContent=waiting && code!==now[i]?'from the next sentence':!on || !s.direction || waiting?ownName(code):spoken?'being spoken':code===shown?'on the screen':ownName(code);
  });
}
function languageMenus(){
  const all=[...settings.menu.languages].sort((a,b)=>nameOf(a).localeCompare(nameOf(b)));
  halves.forEach(([,sel],i)=>{
    if(sel.options.length!==all.length || sel.dataset.of!==all.join()){
      sel.replaceChildren(...all.map(c=>new Option(nameOf(c),c))); sel.dataset.of=all.join();
    }
    sel.value=pair()[i];
  });
  languages();
}
halves.forEach(([,sel],i)=>sel.addEventListener('change',()=>{
  const two=[...pair()], was=two[i];
  if(two[1-i]===sel.value) two[1-i]=was;                 // the other half's: they change places
  two[i]=sel.value;
  set({langs:two.join()});
}));

// ---- the screen ------------------------------------------------------------------------------
// With a projector plugged in as a second display, the window opens there and fills it, if the
// browser lets a page do so (it asks once). Otherwise it is a window to drag there. One that is
// showing is not opened again at the first press, and one that fills its screen is not brought to
// the front either: both take it out of full screen in the middle of a sentence.
let wall=null, asked=0;
const fills=w=>{ try{ return !!w.document.fullscreenElement || w.innerHeight>=w.screen.height-1; }catch{ return false; } };
$('screenBtn').addEventListener('click',async()=>{
  if(status.screens && Date.now()-asked>12000){
    if(wall && !wall.closed && !fills(wall)) return wall.focus();
    asked=Date.now();
    return tip('The screen is on already. To open it anew, press Screen once more.');
  }
  asked=0;
  let where='width=1280,height=400';
  try{
    if(screen.isExtended && window.getScreenDetails){
      const d=await window.getScreenDetails(), to=d.screens.find(x=>x!==d.currentScreen && !x.isPrimary)||d.screens.find(x=>x!==d.currentScreen);
      if(to) where='popup,left='+to.availLeft+',top='+to.availTop+',width='+to.availWidth+',height='+to.availHeight+',fullscreen';
    }
  }catch(e){ log('info','the screen: '+e.message); }      // not allowed: an ordinary window
  wall=window.open('/projector','aronProjector',where);
  if(!wall) tip('The browser held the window back. Press Screen again, or allow pop-ups for this page.');
});

// ---- the sheets: Settings and Help -------------------------------------------------------------
const settingsSheet=$('settings'), helpSheet=$('help');
$('setBtn').addEventListener('click',()=>{ settingsSheet.showModal(); if(settings.caps.tts) voice.loadVoices(); });
$('helpBtn').addEventListener('click',()=>helpSheet.showModal());
// A click beside a sheet closes it; one on an empty part of it does not.
for(const d of [settingsSheet,helpSheet]){
  const beside=e=>{ const r=d.getBoundingClientRect(); return e.target===d && (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom); };
  let from=false;
  d.addEventListener('pointerdown',e=>{ from=beside(e); });
  d.addEventListener('click',e=>{ if(e.target.closest('[data-close]') || (from && beside(e))) d.close(); });
}
const switches={autoMode:$('autoMode'),autoPrayer:$('autoPrayer')}, web={webText:$('webText'),webSpeech:$('webSpeech')};
for(const [k,box] of Object.entries(switches)) box.addEventListener('change',()=>set({[k]:box.checked}));
for(const [k,box] of Object.entries(web)) box.addEventListener('change',()=>set({[k]:box.checked?pair():[]}));
settings.onSettings(()=>{
  const {values:v, caps}=settings;
  for(const [k,box] of Object.entries(switches)) box.checked=!!v[k];
  for(const [k,box] of Object.entries(web)) box.checked=!!(v[k]||[]).length;
  web.webSpeech.disabled=!web.webText.checked;
  $('webSec').hidden=!caps.publish;
  const most=Math.max(3,caps.projector_lines||3);
  $('linesSeg').replaceChildren(...[[most,most+' lines'],[2,'2 lines, larger']].map(([n,text])=>{
    const b=el('button','',text); b.type='button'; b.setAttribute('aria-pressed',v.wallLines===n?'true':'false');
    b.addEventListener('click',()=>set({wallLines:n}));
    return b;
  }));
  languageMenus(); about();
});
const NAMES={'gpt-6-luna':'GPT-6 Luna','gpt-6.1-terra':'GPT-6.1 Terra','gpt-6.2-sol':'GPT-6.2 Sol'}, named=m=>NAMES[m]||m;
function about(){
  const {caps, plan, values}=settings;
  // What runs is named, though none of it is chosen here.
  const lines=[['Speech-to-text','Soniox '+(caps.soniox_model||'').replace(/^stt-rt-/,'')],
    ['Translation','Soniox'+(plan.router?', doubtful lines by '+named(values.model):'. For better quality, add OPENAI_API_KEY to .env and restart')]];
  if(plan.router) lines.push(['Checks',named(caps.router_model)+(caps.join_judge && caps.join_judge!=='off'?', and '+named(caps.join_model)+' for punctuation':'')]);
  if(caps.projector_wallpaper) lines.push(['Screen background','the picture set in .env']);
  lines.push(['Version',caps.version||'']);
  $('about').replaceChildren(...lines.map(([what,x])=>{ const li=el('li'); li.append(el('b','',what+': '),x); return li; }));
  $('voiceLag').textContent=Math.round(plan.voice?.delay_s ?? 10);
  $('screenHelp').textContent='On another computer: '+caps.lan_url; $('screenHelp').hidden=!caps.lan_url;
}

// ---- light and dark ----------------------------------------------------------------------------
const THEME='ct_theme', themeBtn=$('themeToggle');
function theme(t){
  document.documentElement.dataset.theme=t==='light'?'light':'';
  themeBtn.title=t==='light'?'Switch to dark':'Switch to light'; themeBtn.setAttribute('aria-label',themeBtn.title);
}
theme(localStorage.getItem(THEME)||(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'));
themeBtn.addEventListener('click',()=>{
  const t=document.documentElement.dataset.theme==='light'?'dark':'light';
  localStorage.setItem(THEME,t); theme(t);
});

// ---- downloads and the event log -----------------------------------------------------------------
const menu=$('dlMenu'), menuBtn=$('dlBtn');
const openMenu=on=>{ menu.hidden=!on; menuBtn.setAttribute('aria-expanded',on?'true':'false'); };
menuBtn.addEventListener('click',()=>openMenu(menu.hidden));
document.addEventListener('click',e=>{ if(!menu.hidden && !e.target.closest('.dlwrap')) openMenu(false); });
const wrap=menu.parentElement;
wrap.addEventListener('keydown',e=>{ if(e.key==='Escape' && !menu.hidden){ openMenu(false); menuBtn.focus(); } });
wrap.addEventListener('focusout',e=>{ if(e.relatedTarget && !wrap.contains(e.relatedTarget)) openMenu(false); });
$('dlHtml').addEventListener('click',()=>{ openMenu(false); if(J.started) record.downloadSession(); else tip('There is no transcript yet.'); });
$('dlAudio').addEventListener('click',()=>{
  openMenu(false);
  const a=el('a'); a.href='/record/download?fmt=zip'; document.body.append(a); a.click(); a.remove();
});
const logBox=$('log'), diag=$('diag'), line=e=>e.t+'  '+(e.level==='info'||e.level==='ok'?'':e.level+': ')+e.msg+'\n';
record.onLog(e=>{ if(diag.open){ logBox.append(line(e)); logBox.scrollTop=logBox.scrollHeight; } });
diag.addEventListener('toggle',()=>{ logBox.textContent=diag.open?record.LOG.map(line).join(''):''; logBox.scrollTop=logBox.scrollHeight; });
$('diagCopy').addEventListener('click',()=>navigator.clipboard.writeText(record.LOG.map(line).join('')).then(
  ()=>log('ok','copied'),()=>log('warn','the browser did not let the page copy')));
$('diagNet').addEventListener('click',async e=>{
  const b=e.currentTarget; b.disabled=true; log('info','testing the connection…');
  try{
    const d=await (await fetch('/netdiag',{cache:'no-store'})).json(), ms=h=>Math.round((h.dns||0)+(h.tcp?.avg||0)+(h.tls?.avg||0));
    for(const h of d.hosts||[]) log(h.error?'warn':'info',h.label+': '+(h.error?h.error+' failed':ms(h)+' ms'+(h.loss?', '+h.loss+' lost':'')));
  }catch(err){ log('warn','the test failed: '+err.message); }
  b.disabled=false;
});

// ---- the page opens -----------------------------------------------------------------------------
devices.refreshDevices();
settings.loadCaps().then(()=>{
  const {caps}=settings;
  chan.chan.open();
  player.takeAudioMime(caps.audio_mime);
  if(caps.stt_stream===false) say(NO_KEY);
  $('listen').disabled=caps.stt_stream===false;
  return captions.resume();
}).then(()=>rejoin(captions.here)).then(scheduled);

// Opened as /?autostart=1 by a scheduled task before a service (docs/scheduled-start.md): the
// website's captions go on, if there is one, and it starts as if Start had been pressed.
async function scheduled(){
  if(new URLSearchParams(location.search).get('autostart')!=='1') return;
  history.replaceState(null,'',location.pathname);
  try{ await chan.chan.cmd('service.scheduled',{}); }catch(e){ log('warn','website captions: '+e.message); }
  if(capture.listening) return;
  log('info','starting by itself, as scheduled');
  await capture.startAlone(start);
}
