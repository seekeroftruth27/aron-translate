// The service's languages as tags beside the transcript, up to five (2026-12-14). The tag picked
// shows its language's column beside the original. Above it, where that language goes: its own
// projector (/projector?lang=xx), its captions on the website and its speech for phones. Its
// settings hold those and Remove. Everything else is the same for every language, in Settings.
// The tags are the languages menu's choice (languages.js): + adds one; the × on a tag, or Remove in
// its settings, takes it away.
import {$, langMenu} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {activeSrc, langs, maxTargets, setLangs, voiceCan} from './languages.js';
import {plan, saveSettings} from './settings.js';
import {renderLights} from './lights.js';
import {listening} from './listen.js';
import {engHere, showLane} from './transcript.js';

const nameOf=c=>LANG_NAMES[c]||c;
// What goes to the website, language by language (the settings webText and webSpeech). A
// language added starts with neither: its tag's settings turn on what it needs.
export let webText=[], webSpeech=[];
// The languages that are in the service because a phone on the website asked (the setting
// webAsked, aron/asks.py). The server's alone to change.
export let webAsked=[];
// The tag picked here. Not a setting: another window may look at another language.
let viewLang='';
try{ viewLang=localStorage.getItem('ct_view_lang')||''; }catch(e){}
export function viewed(){ return langs.includes(viewLang) ? viewLang : langs[0]; }
export function setView(code){
  if(!langs.includes(code)) return;
  viewLang=code;
  try{ localStorage.setItem('ct_view_lang',code); }catch(e){}
  renderLanes();
}

// ---- the website, language by language --------------------------------------------
// The switches show effective routes. webText and webSpeech hold the requested settings.
export function laneOut(){ return plan.out||{text:[],speech:[]}; }
export function webOn(){ return !!plan.out?.web; }
// A change made in another window, or by the server.
export function takeLanes(key, v){
  if(!Array.isArray(v)) return;
  if(key==='webText') webText=v.slice(); else if(key==='webSpeech') webSpeech=v.slice();
  else if(key==='webAsked') webAsked=v.slice();
  renderLanes();
}
function setWeb(code, what, on){
  if(!caps.publish || (what==='speech' && !caps.tts)) return renderLanes();   // nothing to send it to
  const list=what==='speech' ? webSpeech : webText;
  const has=list.includes(code);
  if(has===!!on) return;
  const next=on ? list.concat(code) : list.filter(c=>c!==code);
  if(what==='speech') webSpeech=next; else webText=next;
  log('info',nameOf(code)+': '+(what==='speech'?'speech on phones ':'website captions ')+(on?'ON':'OFF'));
  renderLanes();
  renderLights();                                   // the Web light
  saveSettings();
}
// Keep the viewed tag local while the engine retires a removed target's routes.
export function lanesFollow(added){
  // One that came on request is not looked at by itself: the operator is watching another.
  if(added && langs.includes(added) && !webAsked.includes(added)) viewLang=added;
  renderLanes();
}
// ---- what a tag says --------------------------------------------------------------
// The language the voice in the room says now: the row's own caption (aron/pipeline/direction.py).
export function voiceLang(){ return engHere?.voice_lang||''; }
const ICON={
  x:'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7l10 10M17 7L7 17"/></svg>',
  source:'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0"/></svg>',
  voice:'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.2L12 5.5v13l-4.8-4H4z"/><path d="M15.8 9.2a4 4 0 0 1 0 5.6"/></svg>',
  phone:'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18h2"/></svg>',
};
const phones=n=>n+(n===1?' phone':' phones');
// 2026-12-14: "source" (the language being spoken, a microphone) and "voice" (the one the voice in
// the room says, a speaker): "spoken" read as either.
function tagNote(code){
  if(code===activeSrc) return ['source','source','Already in this language. Translation resumes when the speaker changes language.'];
  if(code===voiceLang()) return ['voice','voice','The voice in the room says this language now'];
  if(laneOut().text.includes(code)){
    // With requests taken, the website says how many phones read each language.
    const n=asks.reading?.[code]||0, came=webAsked.includes(code);
    return [n?'phone':'', n?String(n):came?'asked':'website',
            'Its captions go to the website'+(came?'. It came on request':'')+(n?'. '+phones(n)+' read'+(n===1?'s':'')+' it now':'')];
  }
  return ['','',''];
}
const tagsEl=$('tags');
// Each tag: the language's button, and in its corner an × that takes it away (Delete on the tag
// does the same).
function renderTags(){
  const v=viewed();
  if(tagsEl.childNodes.length!==langs.length || [...tagsEl.childNodes].some((w,i)=>w.dataset.code!==langs[i])){
    tagsEl.textContent='';
    for(const code of langs){
      const w=document.createElement('div');
      w.className='tagw'; w.setAttribute('role','presentation'); w.setAttribute('data-code',code);
      const b=document.createElement('button');
      b.type='button'; b.className='tag'; b.setAttribute('role','tab'); b.setAttribute('data-code',code);
      b.appendChild(document.createTextNode(code.toUpperCase()));
      b.appendChild(document.createElement('small'));
      b.addEventListener('click',()=>setView(code));
      b.addEventListener('keydown',e=>{ if(e.key==='Delete'){ e.preventDefault(); removeAsk(code); } });
      const x=document.createElement('button');
      x.type='button'; x.className='tagx'; x.tabIndex=-1; x.setAttribute('aria-hidden','true');   // Delete, for the keyboard
      x.innerHTML=ICON.x;
      x.addEventListener('click',e=>{ e.stopPropagation(); removeAsk(code); });
      w.appendChild(b); w.appendChild(x);
      tagsEl.appendChild(w);
    }
  }
  for(const w of tagsEl.childNodes){
    const code=w.dataset.code, b=w.firstChild, x=w.lastChild, [icon,word,why]=tagNote(code), small=b.querySelector('small');
    const arm=armed===code, one=langs.length<2;
    b.setAttribute('aria-selected',code===v?'true':'false');
    b.classList.toggle('source',icon==='source');
    w.classList.toggle('arm',arm);
    small.innerHTML=arm ? 'remove?' : (icon?ICON[icon]:'')+word;
    b.title=nameOf(code)+(why?': '+why[0].toLowerCase()+why.slice(1):'')+'.'+(one ? '' : arm ? ' Click × again to remove it.' : ' Delete or × removes it.');
    x.hidden=one;
    x.title=arm ? 'Click again to remove '+nameOf(code) : 'Remove '+nameOf(code);
  }
  const add=$('langBtn'), full=langs.length>=maxTargets();
  add.disabled=full;
  add.title=full ? 'Remove a target before adding another.' : 'Choose up to '+maxTargets()+' translation targets.';
  $('tagCount').textContent=langs.length+' of '+maxTargets();
  if(full && !langMenu.hidden){ langMenu.hidden=true; add.setAttribute('aria-expanded','false'); }
}

// ---- languages on request ---------------------------------------------------------------
// A phone on the website asks for a language the service does not have (aron/asks.py): its tag
// waits under the others, dashed. A click adds it, with its captions on the website; its ×
// turns it down until Clear. With "Add them without asking" they join by themselves and never
// wait here.
export let asks={on:false,old:false,asks:[],reading:{}};
export function takeAsks(v){
  if(!v || typeof v!=='object') return;
  asks={on:!!v.on, old:!!v.old, asks:Array.isArray(v.asks)?v.asks:[], reading:v.reading||{}};
  renderAsks();
  if(langs.length) renderTags();                       // the phones reading each language
}
function answer(code, yes){
  chan.cmd(yes?'asks.accept':'asks.dismiss',{lang:code}).then(
    ()=>{ if(yes) setView(code); },
    e=>log('warn',nameOf(code)+': '+e.message));
}
const asksEl=$('asks');
export function renderAsks(){
  const on=$('webAsk').checked && !!caps.publish;
  $('askAutoWrap').classList.toggle('hide',!on);
  $('askHelp').textContent=on && asks.old
    ? 'The website\'s files are from before this: upload web/captions again (README there).'
    : 'A phone on the website may ask for a language. The request shows beside the tags.';
  const list=on ? asks.asks.filter(a=>a && typeof a.lang==='string') : [];
  $('asksHead').hidden=!list.length;
  asksEl.textContent='';
  for(const {lang:code,n} of list){
    const w=document.createElement('div');
    w.className='tagw'; w.setAttribute('role','presentation'); w.setAttribute('data-code',code);
    const b=document.createElement('button');
    b.type='button'; b.className='tag ask'; b.setAttribute('data-code',code);
    b.appendChild(document.createTextNode(code.toUpperCase()));
    const small=document.createElement('small');
    small.innerHTML=ICON.phone+(+n||1);
    b.appendChild(small);
    const here=langs.includes(code);
    b.title=nameOf(code)+': '+phones(+n||1)+' on the website ask'+((+n||1)===1?'s':'')+' for it. Click to '
      +(here ? 'put its captions on the website.' : 'add it, with its captions on the website.')+' × turns it down until Clear.';
    b.addEventListener('click',()=>answer(code,true));
    const x=document.createElement('button');
    x.type='button'; x.className='tagx'; x.innerHTML=ICON.x;
    x.title='Not in this service: '+nameOf(code)+' is not offered again until Clear';
    x.setAttribute('aria-label',x.title);
    x.addEventListener('click',e=>{ e.stopPropagation(); answer(code,false); });
    w.appendChild(b); w.appendChild(x);
    asksEl.appendChild(w);
  }
}

// ---- the lane's header and its settings ----------------------------------------------
const setPanel=$('laneSettings');
function projUrl(code){ return location.origin+'/projector?lang='+encodeURIComponent(code); }
// What another computer needs to open it: Áron open to the network, and this computer's address
// where the page was opened by a name only this computer knows.
function elsewhere(){
  const host=location.hostname, loop=/^(localhost|127\.|\[?::1\]?$)/.test(host);
  const addr=loop ? 'this computer\'s address in place of '+host : '';
  if(caps.lan) return addr ? ' On another computer, put '+addr+'.' : '';
  return ' Another computer needs CT_LAN=1 in the .env file'+(addr ? ', and '+addr : '')+'.';
}
function renderHead(){
  const v=viewed(), name=nameOf(v), out=laneOut(), pub=!!caps.publish, voices=pub && !!caps.tts;
  $('laneName').textContent=name;
  const [icon,word,why]=tagNote(v), now=$('laneNow'), says=icon==='source' || icon==='voice';   // as its tag says
  now.innerHTML=says ? ICON[icon]+word : '';
  now.title=says ? why+'.' : '';
  $('laneSetTxt').textContent=name+' settings';
  $('laneSet').title=name+' settings: its projector\'s address, the website, Remove';
  $('laneProj').title='Open a projector window for '+name+' alone. Its address is in '+name+' settings.';
  const web=$('laneWeb'), sp=$('laneSpeech');
  web.classList.toggle('hide',!pub); sp.classList.toggle('hide',!voices);
  web.setAttribute('aria-pressed',out.text.includes(v)?'true':'false');
  sp.setAttribute('aria-pressed',out.speech.includes(v)?'true':'false');
  web.title=(out.text.includes(v)?'On':'Off')+': '+name+' captions on the website. Click to turn them '+(out.text.includes(v)?'off.':'on.');
  const reads=out.text.includes(v), first='Turn on '+name+' captions first: phones listen beside them.';
  sp.title=!voiceCan(v) ? 'The voice picked in Settings cannot say '+name+'.' : !reads ? first
    : (out.speech.includes(v)?'On':'Off')+': phones reading '+name+' can listen to it. Click to turn it '+(out.speech.includes(v)?'off.':'on.');
  sp.disabled=!voiceCan(v) || !reads;
  // the settings
  $('lsetTitle').textContent='For '+name+' only';
  $('lsetProjHelp').textContent='A screen for '+name+' alone. Open it on the computer driving the projector, or give the address to a browser source.'
    +elsewhere();
  $('lsetProjUrl').textContent=projUrl(v);
  $('lsetWebSec').classList.toggle('hide',!pub); $('lsetNoWeb').classList.toggle('hide',pub);
  const wb=$('lsetWeb'), sb=$('lsetSpeech');
  wb.checked=out.text.includes(v); sb.checked=out.speech.includes(v);
  sb.disabled=!caps.tts || !voiceCan(v) || !reads;
  $('lsetWebHelp').textContent='Phones that pick '+name+' read it.';
  $('lsetSpeechHelp').textContent=!caps.tts ? 'Needs a voice: an ElevenLabs or Soniox key.'
    : !voiceCan(v) ? 'The voice picked in Settings cannot say '+name+'.' : !reads ? first
    : 'Phones that pick '+name+' can listen. Spoken for the phones alone when the room\'s voice is saying another language: that costs voice characters.';
  const rm=$('lsetRemove');
  rm.textContent='Remove '+name;
  rm.disabled=langs.length<2;
  rm.title=langs.length<2 ? 'The last language stays: add another first.' : 'Take '+name+' out of this service.';
}
export function renderLanes(){
  if(!langs.length) return;
  renderTags();
  renderHead();
  showLane(viewed());
}
function openSettings(open){
  setPanel.hidden=!open;
  $('laneSet').setAttribute('aria-expanded',open?'true':'false');
  if(open) $('lsetClose').focus({preventScroll:true});
}
$('laneSet').addEventListener('click',()=>openSettings(setPanel.hidden));
$('lsetClose').addEventListener('click',()=>openSettings(false));
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !setPanel.hidden) openSettings(false); });
$('laneProj').addEventListener('click',()=>{
  const v=viewed();
  window.open('/projector?lang='+encodeURIComponent(v),'aronProjector-'+v,'width=1280,height=400');
});
$('laneWeb').addEventListener('click',()=>{ const v=viewed(); setWeb(v,'text',!webText.includes(v)); });
$('laneSpeech').addEventListener('click',()=>{ const v=viewed(); setWeb(v,'speech',!webSpeech.includes(v)); });
$('lsetWeb').addEventListener('change',e=>setWeb(viewed(),'text',e.target.checked));
$('lsetSpeech').addEventListener('change',e=>setWeb(viewed(),'speech',e.target.checked));
$('lsetOpen').addEventListener('click',()=>$('laneProj').click());
$('lsetCopy').addEventListener('click',()=>{
  const url=projUrl(viewed());
  const done=()=>log('info','copied: '+url);
  try{ navigator.clipboard.writeText(url).then(done,()=>log('warn','copy: select the address and copy it by hand')); }
  catch(e){ log('warn','copy: select the address and copy it by hand'); }
});
$('lsetRemove').addEventListener('click',()=>removeLang(viewed()));
// The × on a tag: out at once, or while listening at the second click within four seconds, as
// a slip would stop that language's captions in the middle of a service.
let armed='', armTimer=0;
export const ARM_MS=4000;
function removeAsk(code){
  if(langs.length<2 || !langs.includes(code)) return;
  clearTimeout(armTimer);
  if(listening && armed!==code){
    armed=code;
    armTimer=setTimeout(()=>{ armed=''; renderTags(); },ARM_MS);
    return renderTags();
  }
  armed='';
  removeLang(code);
}
function removeLang(code){
  if(langs.length<2 || !langs.includes(code)) return;
  if(code===viewed()) openSettings(false);           // its settings go with it
  setLangs(langs.filter(c=>c!==code));
}
