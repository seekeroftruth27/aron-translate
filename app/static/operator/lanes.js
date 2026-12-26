// The service's languages as tags beside the transcript, up to five (2026-12-14). The tag picked
// shows its language's column beside the original. Beside its letters three glyphs say where it goes,
// filled while it gets there: a projector, the phones, an output of this computer; and a warning where
// nobody has it. Where it goes is chosen in Settings (places.js), one table for each of the three.
// The tags are the languages menu's choice (languages.js): + adds one; the × on a tag, or Delete,
// takes it away.
import {$, langMenu} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {activeSrc, langs, maxTargets, openLangMenu, setLangs} from './languages.js';
import {listening} from './listen.js';
import {showLane} from './transcript.js';
import {webAsked, where} from './places.js';

const nameOf=c=>LANG_NAMES[c]||c;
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

// The tag looked at is this window's own; a removed language's routes are the engine's to end.
export function lanesFollow(added){
  // One that came on request is not looked at by itself: the operator is watching another.
  if(added && langs.includes(added) && !webAsked.includes(added)) viewLang=added;
  renderLanes();
}
// ---- what a tag says --------------------------------------------------------------
const icon=d=>'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">'+d+'</svg>';
// b: what is filled where the glyph is lit; k: what stays to be seen on it.
export const ICON={
  x:icon('<path d="M7 7l10 10M17 7L7 17"/>'), plus:icon('<path d="M12 5v14M5 12h14"/>'), play:icon('<path d="M8 5.5v13l10.5-6.5z"/>'),
  open:icon('<path d="M13.5 5H19v5.5M19 5l-8 8M17 14v4.5H5.5V7H10"/>'),
  source:icon('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0"/>'),
  bin:icon('<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>'),
  screen:icon('<rect class="b" x="3" y="4.5" width="18" height="12.5" rx="2"/><path d="M8.5 20.5h7"/>'),
  phone:icon('<rect class="b" x="6.5" y="2.5" width="11" height="19" rx="2.6"/><path class="k" d="M10.8 18.2h2.4"/>'),
  speaker:icon('<path class="b" d="M4 9.5h3.2L12 5.5v13l-4.8-4H4z"/><path d="M15.8 9.2a4 4 0 0 1 0 5.6M18.4 6.6a7.6 7.6 0 0 1 0 10.8"/>'),
  vain:icon('<path class="b" d="M12 4.2 2.8 19.8h18.4z"/><path class="k" d="M12 10.2v4.3M12 17.1v.1"/>'),
};
const phones=n=>n+(n===1?' phone':' phones');
/** The glyphs of a tag, and its tooltip. With requests taken, the website says how many phones read each language. */
function tagSays(code){
  const w=where(code), n=asks.reading?.[code]||0, g=(k,more='')=>'<span class="'+k+' '+(w[k]||'no')+'">'+ICON[k]+more+'</span>';
  const now=code===activeSrc ? '. It is being spoken now: its translation goes on when the speaker changes language' : '';
  return {...w, glyphs:g('screen')+g('phone',n?'<b>'+n+'</b>':'')+g('speaker'),
          title:nameOf(code)+': '+w.goes+(webAsked.includes(code)?' · a phone asked for it':'')+(n?' · '+phones(n)+' read it now':'')+now+(w.vain?'. '+w.vain:'')};
}
const tagsEl=$('tags');
/** A tag's button: its letters, and what stands beside them. */
function tagButton(code,cls){
  const b=document.createElement('button');
  b.type='button'; b.className=cls; b.setAttribute('data-code',code);
  if(code.length>2) b.style.fontSize=code.length>3 ? '12px' : '14px';                  // CEB, ZH-HANT
  b.append(code.toUpperCase(),document.createElement('small'));
  return b;
}
// Each tag: the language's button, and in its corner an × that takes it away (Delete on the tag
// does the same).
function renderTags(){
  const v=viewed();
  if(tagsEl.childNodes.length!==langs.length || [...tagsEl.childNodes].some((w,i)=>w.dataset.code!==langs[i])){
    tagsEl.textContent='';
    for(const code of langs){
      const w=document.createElement('div');
      w.className='tagw'; w.setAttribute('role','presentation'); w.setAttribute('data-code',code);
      const b=tagButton(code,'tag'); b.setAttribute('role','tab');
      const warn=document.createElement('span'); warn.className='warn'; warn.innerHTML=ICON.vain; b.appendChild(warn);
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
    const code=w.dataset.code, b=w.firstChild, x=w.lastChild, small=b.querySelector('small'), says=tagSays(code);
    const arm=armed===code, one=langs.length<2;
    b.setAttribute('aria-selected',code===v?'true':'false');
    b.classList.toggle('source',code===activeSrc);
    w.classList.toggle('arm',arm); w.classList.toggle('vain',!!says.vain);
    const html=arm ? 'remove?' : says.glyphs;
    if(small.dataset.is!==html){ small.innerHTML=html; small.dataset.is=html; }
    b.title=says.title+'.'+(one ? '' : arm ? ' Click × again to remove it.' : ' Delete or × removes it.');
    x.hidden=one;
    x.title=arm ? 'Click again to remove '+nameOf(code) : 'Remove '+nameOf(code);
  }
  const add=$('langBtn'), full=langs.length>=maxTargets();
  add.disabled=full;
  add.title=full ? maxTargets()+' languages at most: remove one to add another.' : 'Add a language for people to read';
  $('tagCount').textContent=langs.length+' of '+maxTargets();
  if(full && !langMenu.hidden) openLangMenu(false);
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
    ? 'The website’s files are too old for this: upload web/captions again'
    : $('webAskAuto').checked && on ? 'Phones can ask for a language' : 'Phones can ask for a language, you approve it';
  const list=on ? asks.asks.filter(a=>a && typeof a.lang==='string') : [];
  $('asksHead').hidden=!list.length;
  asksEl.textContent='';
  for(const {lang:code,n} of list){
    const w=document.createElement('div');
    w.className='tagw'; w.setAttribute('role','presentation'); w.setAttribute('data-code',code);
    const b=tagButton(code,'tag ask');
    b.lastChild.innerHTML=ICON.phone+(+n||1);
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

// ---- over its column --------------------------------------------------------------------
// Its name; that it is being spoken now; and in words what its tag warns of.
function renderHead(){
  const v=viewed(), vain=where(v).vain, now=$('laneNow'), html=vain ? ICON.vain : v===activeSrc ? ICON.source : '';
  $('laneName').textContent=nameOf(v);
  now.classList.toggle('vain',!!vain);
  now.innerHTML=html;
  if(html) now.append(vain||'source');
  now.title=!vain && html ? 'It is being spoken now. Its translation goes on when the speaker changes language.' : '';
}
export function renderLanes(){
  if(!langs.length) return;
  renderTags();
  renderHead();
  showLane(viewed());
}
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
  setLangs(langs.filter(c=>c!==code));
}
