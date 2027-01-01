// The languages people read, in their order: what is said is translated into each. Which one is
// being spoken is the engine's to hear, and it may be another.
import {$, langBtn, langMenu, modelSel, ttsBox} from './dom.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {menu, plan, saveSettings, showPending, syncRouterUI} from './settings.js';
import {layLanes} from './transcript.js';
import {renderPlaces} from './places.js';
import {voiceLabel} from './lights.js';
import {lanesFollow, renderLanes, setView} from './lanes.js';

export let langs=['en'], activeSrc='', bands=null;
export function maxTargets(){ return menu.max_targets??5; }
export function several(){ return langs.length>1; }
export function takeDirection(s){
  activeSrc=s.listening ? s.direction||'' : '';
  bands=s.listening ? s.bands : null;
  showPending(!!s.pending);
  renderLangUI();
}
export function dirLabel(){ return 'Auto → '+langs.join(' + '); }
export function heardLang(c){ return !caps.heard_languages || !caps.heard_languages.length || caps.heard_languages.includes(c); }
function langUsable(c){ return (plan.targets||caps.target_languages).includes(c); }
export function voiceCan(c){ return !c || (plan.voice?.languages||[]).includes(c); }
export function setLangs(valid){
  if(!valid.length || valid.join(',')===langs.join(',')) return;
  const added=valid.filter(c=>!langs.includes(c));
  langs=valid;
  log('info',dirLabel());
  const mute=langs.filter(c=>!voiceCan(c));
  if(caps.tts && ttsBox.checked && mute.length) log('warn',mute.join(', ')+' · captions only');
  lanesFollow(added.length===1 ? added[0] : '');
  syncRouterUI(false);
  renderLangUI();
  layLanes();
  saveSettings();
}
function toggleLang(code){
  if(langs.includes(code)){
    if(langs.length===1) return renderLangUI();   // the last one can't be unticked
                                                  // (re-render: the box is already
                                                  // clear and has to be put back)
    return setLangs(langs.filter(c=>c!==code));
  }
  if(!langUsable(code)) return renderLangUI();
  if(langs.length>=maxTargets()){
    log('warn',maxTargets()+' languages at most. Remove one to add another.');
    return renderLangUI();
  }
  setLangs(langs.concat(code));
  if(langs.includes(code)) openLangMenu(false);     // its tag shows it
}
// ---- the languages used here before: one click in the menu ---------------------------------
// The setting langsUsed, the newest first: the server's alone to change.
const USED_SHOWN=5;
let used=[];
export function takeUsed(v){ if(Array.isArray(v)) used=v.slice(); }
function renderUsed(){
  const row=langMenu.querySelector('.used'); if(!row) return;
  const list=used.filter(c=>!langs.includes(c) && langUsable(c)).slice(0,USED_SHOWN);
  row.hidden=!list.length || !!langMenu.querySelector('.find')?.value.trim();
  row.textContent='';
  const head=document.createElement('span'); head.textContent='Used before'; row.appendChild(head);
  for(const code of list){
    const b=document.createElement('button'); b.type='button'; b.className='btn sm'; b.dataset.code=code; b.textContent=LANG_NAMES[code]||code;
    b.addEventListener('click',()=>toggleLang(code));
    row.appendChild(b);
  }
}
// ---- finding one ---------------------------------------------------------------------------
// By its name in English, in the language itself (Română, Українська) or its code, typed without
// its accents. What begins with the letters typed comes first, then a word that does.
const fold=s=>String(s).normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
function ownName(code){ try{ return new Intl.DisplayNames([code],{type:'language'}).of(code)||''; }catch(e){ return ''; } }
const namesOf={};
function matches(code,q){
  const names=namesOf[code]??=[LANG_NAMES[code]||code, ownName(code), code].map(fold);
  return names.some(n=>n.startsWith(q)) ? 1 : names.some(n=>n.split(/[\s(-]+/).some(w=>w.startsWith(q))) ? 2
    : names.some(n=>n.includes(q)) ? 3 : 0;
}
function findLangs(){
  const q=fold(langMenu.querySelector('.find').value.trim());
  let any=false, off=false, star=false;
  for(const el of langMenu.querySelectorAll('label')){
    const at=q ? matches(el.dataset.code,q) : 1, other=el.classList.contains('off');
    el.style.display=at ? '' : 'none';
    el.style.order=q ? at+(other?10:0) : '';           // those of another Model stay under their heading
    any=any||!!at; off=off||(!!at&&other); star=star||(!!at&&!heardLang(el.dataset.code));
  }
  const head=langMenu.querySelector('.others'); if(head){ head.hidden=!off; head.style.order=q?10:''; }
  langMenu.querySelector('.none').hidden=any;
  langMenu.querySelector('.starnote').hidden=!star;
  renderUsed();
}
// Enter takes the first of them: one that is here already is shown.
function takeFirst(){
  const on=[...langMenu.querySelectorAll('label')].filter(l=>l.style.display!=='none' && !l.classList.contains('off'));
  const first=on.sort((a,b)=>(+a.style.order||0)-(+b.style.order||0))[0];
  if(!first) return;
  const code=first.dataset.code;
  if(langs.includes(code)){ setView(code); openLangMenu(false); } else toggleLang(code);
}
export function openLangMenu(open){
  langMenu.hidden=!open;
  langBtn.setAttribute('aria-expanded',open?'true':'false');
  if(!open) return;
  const find=langMenu.querySelector('.find'); if(!find) return;
  find.value=''; findLangs(); langMenu.scrollTop=0;
  find.focus({preventScroll:true});
}

export function renderLangUI(){
  let stars=0;
  for(const el of langMenu.querySelectorAll('label')){
    const code=el.dataset.code, on=langs.includes(code), ok=langUsable(code);
    el.classList.toggle('picked',on);
    el.classList.toggle('off',!ok);
    el.firstChild.checked=on;
    el.firstChild.disabled=!ok;
    const tags=[];
    // * = Soniox does not translate into it: a translator Model has to, and
    // the language is one-way (Soniox does not hear it either).
    const star=!heardLang(code);
    el.querySelector('.star').textContent=star?'*':'';
    stars+=star;
    if(ok && caps.tts && !voiceCan(code)) tags.push(['no voice',voiceLabel()+' cannot speak it: captions only.']);
    const t=el.querySelector('.tags');
    t.innerHTML='';
    for(const [txt,tip] of tags){ const s=document.createElement('span'); s.className='tag'; s.textContent=txt; s.title=tip; t.appendChild(s); }
    el.title=ok ? (star ? 'This one needs a translation model.' : '') : (modelSel.value==='none-fast'?'none, fast':modelSel.value)+' does not write it well enough for the screen. '
      +'Captioned by: '+(menu.alternatives?.[code]?.join(', ')||'no Model yet')+'.';
    // The one being spoken now says so.
    const spoken=el.querySelector('.spoken');
    if(spoken){ spoken.hidden=!(on && code===activeSrc); spoken.textContent='source'; }
  }
  const note=langMenu.querySelector('.starnote'); if(note) note.hidden=!stars;
  renderUsed();
  for(const o of modelSel.options) o.disabled=!plan.models?.includes(o.value);
  renderLanes(); renderPlaces();
}
export function buildLangMenu(){
  langMenu.innerHTML='<div class="hint">Up to '+maxTargets()+' to read, the spoken one is auto-detected</div>';
  const find=document.createElement('input');
  find.type='search'; find.className='find'; find.placeholder='Find a language'; find.setAttribute('aria-label','Find a language');
  find.addEventListener('input',findLangs);
  find.addEventListener('keydown',e=>{ if(e.key==='Enter'){ e.preventDefault(); takeFirst(); } });
  langMenu.appendChild(find);
  const before=document.createElement('div'); before.className='used'; before.hidden=true;
  langMenu.appendChild(before);
  const note=document.createElement('div'); note.className='hint starnote'; note.hidden=true;
  note.textContent='* Needs a translation model';
  langMenu.appendChild(note);
  // What this Model can write first; the rest after a divider, greyed, each
  // naming the Models that can.
  const byName=(a,b)=>(LANG_NAMES[a]||a).localeCompare(LANG_NAMES[b]||b);
  const yes=caps.target_languages.filter(langUsable).sort(byName);
  const no=caps.target_languages.filter(c=>!langUsable(c)).sort(byName);
  const list=document.createElement('div'); list.className='list';
  for(const code of [...yes,...no]){
    if(code===no[0]){
      const d=document.createElement('div'); d.className='hint others';
      d.textContent='With another Model';
      list.appendChild(d);
    }
    const l=document.createElement('label');
    l.dataset.code=code;
    const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=langs.includes(code);
    l.appendChild(cb);
    l.appendChild(document.createTextNode(LANG_NAMES[code]||code));
    const star=document.createElement('span'); star.className='star'; l.appendChild(star);
    const tags=document.createElement('span'); tags.className='tags'; l.appendChild(tags);
    const spoken=document.createElement('span'); spoken.className='tag spoken'; spoken.hidden=true; l.appendChild(spoken);
    // Listen after the checkbox changes so renderLangUI can put the last one's tick back.
    cb.addEventListener('change',()=>toggleLang(code));
    list.appendChild(l);
  }
  const none=document.createElement('div'); none.className='hint none'; none.hidden=true; none.textContent='No language by that name.';
  langMenu.append(list,none);
  renderLangUI();
}
langBtn.addEventListener('click',e=>{
  e.stopPropagation();
  openLangMenu(langMenu.hidden);
});
document.addEventListener('click',e=>{ if(!langMenu.hidden && !langMenu.contains(e.target) && e.target!==langBtn) openLangMenu(false); });
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !langMenu.hidden) openLangMenu(false); });

export function buildLangMenus(){
  // Applying the initial model normally built the picker already.
  if(!langMenu.querySelector('label')) buildLangMenu();
  layLanes(); renderPlaces();
}
