// Ordered translation targets. Only the engine identifies the source.
import {$, langBtn, langMenu, modelSel, ttsBox} from './dom.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {menu, plan, saveSettings, showPending, syncRouterUI} from './settings.js';
import {layLanes} from './transcript.js';
import {wallBandsFollow} from './outputs.js';
import {voiceLabel} from './lights.js';
import {lanesFollow, renderLanes} from './lanes.js';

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
  layLanes(); wallBandsFollow();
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
    log('warn','Choose up to '+maxTargets()+' targets. Remove one before adding another.');
    return renderLangUI();
  }
  setLangs(langs.concat(code));
  if(langs.includes(code)){ langMenu.hidden=true; langBtn.setAttribute('aria-expanded','false'); }   // its tag shows it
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
    el.title=ok ? (star ? 'This target needs a translation model.' : '') : (modelSel.value==='none-fast'?'none, fast':modelSel.value)+' does not write it well enough for the screen. '
      +'Captioned by: '+(menu.alternatives?.[code]?.join(', ')||'no Model yet')+'.';
    // Mark a target when the speaker is already using it.
    const spoken=el.querySelector('.spoken');
    if(spoken){ spoken.hidden=!(on && code===activeSrc); spoken.textContent='source'; }
  }
  const note=langMenu.querySelector('.starnote'); if(note) note.hidden=!stars;
  for(const o of modelSel.options) o.disabled=!plan.models?.includes(o.value);
  renderLanes();
}
export function buildLangMenu(){
  langMenu.innerHTML='<div class="hint">Choose up to '+maxTargets()+' translation targets. Áron detects the spoken language and translates into each other selected language.</div>';
  const find=document.createElement('input');
  find.type='search'; find.className='find'; find.placeholder='Find a language';
  find.addEventListener('input',()=>{
    const q=find.value.trim().toLowerCase();
    for(const el of langMenu.querySelectorAll('label'))
      el.style.display=(!q || (LANG_NAMES[el.dataset.code]||el.dataset.code).toLowerCase().includes(q)) ? '' : 'none';
  });
  langMenu.appendChild(find);
  const note=document.createElement('div'); note.className='hint starnote'; note.hidden=true;
  note.textContent='* Target not supported by Soniox translation: use a more capable Model.';
  langMenu.appendChild(note);
  // What this Model can write first; the rest after a divider, greyed, each
  // naming the Models that can.
  const byName=(a,b)=>(LANG_NAMES[a]||a).localeCompare(LANG_NAMES[b]||b);
  const yes=caps.target_languages.filter(langUsable).sort(byName);
  const no=caps.target_languages.filter(c=>!langUsable(c)).sort(byName);
  for(const code of [...yes,...no]){
    if(code===no[0]){
      const d=document.createElement('div'); d.className='hint';
      d.textContent='With another Model';
      langMenu.appendChild(d);
    }
    const l=document.createElement('label');
    l.dataset.code=code;
    const cb=document.createElement('input'); cb.type='checkbox'; cb.checked=langs.includes(code);
    l.appendChild(cb);
    l.appendChild(document.createTextNode(LANG_NAMES[code]||code));
    const star=document.createElement('span'); star.className='star'; l.appendChild(star);
    const tags=document.createElement('span'); tags.className='tags'; l.appendChild(tags);
    const spoken=document.createElement('span'); spoken.className='tag spoken'; spoken.hidden=true; l.appendChild(spoken);
    // Listen after the checkbox changes so renderLangUI can restore the last target.
    cb.addEventListener('change',()=>toggleLang(code));
    langMenu.appendChild(l);
  }
  renderLangUI();
}
langBtn.addEventListener('click',e=>{
  e.stopPropagation();
  const open=langMenu.hidden;
  langMenu.hidden=!open;
  langBtn.setAttribute('aria-expanded',open?'true':'false');
});
document.addEventListener('click',e=>{
  if(!langMenu.hidden && !langMenu.contains(e.target) && e.target!==langBtn){
    langMenu.hidden=true; langBtn.setAttribute('aria-expanded','false');
  }
});
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !langMenu.hidden){
  langMenu.hidden=true; langBtn.setAttribute('aria-expanded','false'); } });

export function buildLangMenus(){
  // Applying the initial model normally built the picker already.
  if(!langMenu.querySelector('label')) buildLangMenu();
  layLanes(); wallBandsFollow();
}
