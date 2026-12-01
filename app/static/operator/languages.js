// The service's languages and their direction: one language or a pair, which side is being
// spoken, and Swap and Auto.
import {autoBtn, langBtn, langMenu, modelSel, swapBtn, ttsBox} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {saveSettings, syncRouterUI} from './settings.js';
import {listening, restartSonioxSocket} from './listen.js';
import {engineOurs} from './transcript.js';
import {elModelId, ttsProvider} from './voice.js';

// ---- the service's languages ----------------------------------------------
// ONE control, and the NUMBER TICKED is the mode:
//   one language  -- translate anything spoken into that language. Soniox gets
//                    no hint and identifies the source itself, which is what
//                    covers a visiting speaker in a language nobody predicted.
//   two languages -- a bilingual service. Both go to Soniox as hints, and each
//                    unit is translated into whichever of the two is NOT being
//                    spoken. Direction is tracked by activeSrc below.
// There is deliberately no separate "source" picker any more: Soniox identifies
// the source language perfectly well on its own, so asking the operator to name
// it was friction that bought nothing.
// The lists from /caps (scripts/languages.py): model_languages is what each
// translator can caption, as measured (validation/results/2026-10-25-caption-
// languages); "none-fast" is Soniox's own 60, and a model not measured gets
// "default", the 29 every translator has written since launch.
// heard_languages is what Soniox hears, so only these can be a side of a pair
// or go through the Router (which starts from Soniox's translation); a
// caption-only language is one-way. voice_languages is what each voice can
// say: a language the voice cannot say is shown and not spoken.
export let langs=['en'];          // 1 or 2 codes, in the order they were ticked
// The room's home language, as the server's tongues gate last said (aron/pipeline/gate.py):
// kept for the record's settings and the next stream's hello.
export let homeLang=localStorage.getItem('ct_home_lang')||'';
const MAX_LANGS=2;
export function sessionPair(){ return langs.length===2 ? langs.slice() : null; }
// An older server sends no heard_languages: everything it offers was Soniox's.
function heardLang(c){ return !caps.heard_languages || !caps.heard_languages.length || caps.heard_languages.includes(c); }
export function allHeard(){ return langs.every(heardLang); }
// What a Model can caption. An older server sends no table: every target, as before.
function captionList(v){
  const m=caps.model_languages||{};
  if(!m.default) return caps.target_languages;
  return m[v] || (v==='none' ? m['none-fast'] : m.default);
}
function langUsable(c){ return caps.target_languages.includes(c) && captionList(modelSel.value).includes(c); }
function modelFits(v){ return langs.every(c=>captionList(v).includes(c)); }
function modelsFor(c){
  return Object.keys(caps.model_languages||{}).filter(v=>v!=='default' && caps.model_languages[v].includes(c))
    .map(v=>v==='none-fast'?'none, fast':v);
}
// Each provider's models need its key server-side.
export function keyFor(v){
  return v.startsWith('claude-')?caps.anthropic!==false : v.startsWith('gpt-')?caps.openai
       : v.startsWith('grok-')?caps.xai : v.startsWith('gemini-')?caps.gemini : true;
}
// After a Model change the operator did not make (a key fallback): drop what
// the new Model cannot write.
export function fitLangsToModel(){
  if(langs.every(langUsable)) return;
  const keep=langs.filter(langUsable);
  log('warn',modelSel.value+' cannot caption '+langs.filter(c=>!langUsable(c)).map(c=>LANG_NAMES[c]||c).join(', ')
      +' — '+(keep.length?'keeping '+keep.map(c=>LANG_NAMES[c]||c).join(', '):'back to English'));
  setLangs(keep.length?keep:['en']);
}
// Can the voice now picked say this language? (ElevenLabs: per model; a model
// the table does not know gets v4's list, as on the server.)
export function voiceCan(c){
  if(!c) return true;                              // a line with no language on record
  const v=caps.voice_languages||{}, code=c==='zh-hant'?'zh':c;
  if(!v.soniox) return true;                       // an older server: no table, no gate
  const list=ttsProvider()==='soniox' ? v.soniox
           : ((v.elevenlabs||{})[elModelId()] || (v.elevenlabs||{}).eleven_v4 || []);
  return list.includes(code);
}
function voiceName(){ return ttsProvider()==='soniox' ? 'Soniox' : 'ElevenLabs '+elModelId(); }
function otherSide(code){ const p=sessionPair(); return p ? (code===p[0]?p[1]:p[0]) : langs[0]; }
// Which side of the pair is being spoken RIGHT NOW -- the one piece of direction
// state. Swap sets it directly; with Auto on the server sets it too (takeDirection).
// Everything else only ever reads it.
export let activeSrc='';
// The last side that was being spoken while a PAIR was configured. activeSrc has
// to name a language that is in the set, so it cannot survive that language
// being unticked -- this can, and setLangs uses it to restore the direction when
// the pair comes back rather than silently reversing it.
let lastPairSrc='';
// What the server's transcript says (transcript.state): the side being spoken, and the
// room's home language.
export function takeDirection(src){ activeSrc=src; lastPairSrc=activeSrc; renderLangUI(); }
export function takeHome(code){ homeLang=code; try{ localStorage.setItem('ct_home_lang',homeLang); }catch(e){} }
// Hints for Soniox. A PAIR is worth hinting (it genuinely narrows the choice);
// a single language is not, because in one-way mode that language is the TARGET
// and the source could be anything -- hinting it would bias transcription toward
// the one language the speaker is least likely to be using.
export function sttHints(){ return sessionPair() || []; }
// One phrasing of "what is this session doing", for every log line that says so.
export function dirLabel(){
  const p=sessionPair();
  return p ? p[0]+'⇄'+p[1]+' ('+activeSrc+'→'+otherSide(activeSrc)+')' : 'any→'+langs[0];
}

export function setLangs(next,{restart=true}={}){
  let valid=next.filter(langUsable).slice(0,MAX_LANGS);
  if(valid.length===2 && !valid.every(heardLang)) valid=valid.slice(-1);   // a pair is two spoken languages
  if(!valid.length) return;                       // never leave the service with no language
  const wasPair=!!sessionPair(), before=langs.join(',');
  if(wasPair && activeSrc) lastPairSrc=activeSrc;      // remember it before it can be clobbered
  langs=valid;
  // Prefer the side that was last being spoken, so unticking a language and
  // putting it back returns the direction the operator had rather than the
  // pair's listed order. Falls back to first -> second when there is nothing to
  // restore (a genuinely new pair).
  const nowPair=langs.length===2, canRestore=nowPair && langs.includes(lastPairSrc);
  if(!langs.includes(activeSrc)) activeSrc = canRestore ? lastPairSrc : langs[0];
  else if(nowPair && !wasPair && canRestore) activeSrc = lastPairSrc;
  if(langs.join(',')!==before){
    log('info','languages → '+langs.map(c=>LANG_NAMES[c]||c).join(langs.length>1?' ⇄ ':' '));
    const mute=langs.filter(c=>!voiceCan(c));
    if(caps.tts && ttsBox.checked && mute.length)
      log('warn',mute.map(c=>LANG_NAMES[c]||c).join(', ')+': '+voiceName()+' has no voice for it — captions only');
    syncRouterUI(false);   // the Router and the Model menu follow the language
  }
  renderLangUI();
  saveSettings();
  // The Soniox handshake bakes in the hints AND the translation mode, so a
  // change of the PAIR (or of mode) needs a fresh socket. A direction flip never
  // does -- two_way is symmetric, so the socket already covers both ways.
  if(restart && listening && (wasPair!==!!sessionPair() || langs.join(',')!==before))
    restartSonioxSocket('languages changed');
}
function toggleLang(code){
  if(langs.includes(code)){
    if(langs.length===1) return renderLangUI();   // the last one can't be unticked
                                                  // (re-render: the box is already
                                                  // clear and has to be put back)
    return setLangs(langs.filter(c=>c!==code));
  }
  // A caption-only language is never half of a pair: ticking one, or ticking
  // anything while one is picked, replaces the choice.
  if(!heardLang(code) || !allHeard()) return setLangs([code]);
  // At the cap, the OLDEST tick gives way -- so ticking a third language reads as
  // "replace the one I picked first", not as a silently ignored click.
  return setLangs(langs.length>=MAX_LANGS ? [langs[langs.length-1],code] : langs.concat(code));
}

// ---- direction controls: one state, two ways to move it --------------------
// autoFlip is a MODE (may the engine move the direction by itself?); swap is an
// ACTION (put it here, now). They sit together as one split button, and the rule
// is the Mic's: doing it by hand takes it off Auto. A swap while auto is on turns
// auto off, and only a tap on Auto turns it back on (2026-11-19: until then a swap
// was a correction auto kept tracking from, which nobody could see on the button).
// With auto off, swap is the only thing that ever moves the direction.
export let autoFlip=true;
export function savedAutoFlip(on){ autoFlip=!!on; }      // as the page opens (loadSettings)
export function setAutoFlip(on){
  autoFlip=!!on;
  renderLangUI();
  saveSettings();
}
function swapDirection(){
  const p=sessionPair();
  if(!p) return;
  const there=engineOurs();                           // the server's direction engine: it says so in the log
  if(there) chan.cmd('direction.swap',{}).catch(()=>{});
  activeSrc=otherSide(activeSrc); lastPairSrc=activeSrc;
  const wasAuto=autoFlip;
  if(autoFlip){ autoFlip=false; saveSettings(); }
  if(!there) log('info','direction swapped → '+(LANG_NAMES[activeSrc]||activeSrc)+' → '
      +(LANG_NAMES[otherSide(activeSrc)]||otherSide(activeSrc))
      +(wasAuto?' (auto-flip off until Auto is tapped)':' (manual)'));
  renderLangUI();
}
// Button face, menu ticks, which controls are live, and the direction badge.
// Called for every change, so the bar never lags the state it describes.
export function renderLangUI(){
  const p=sessionPair();
  // The button states the CONFIGURATION, not the live direction. With Auto on,
  // direction is observed state rather than something the operator set, so an
  // arrow here would misrepresent a picker as a direction control -- the pair
  // reads as a pair ("English + Romanian") and the badge carries the direction.
  // With Auto off the direction IS the configuration, so the arrow belongs.
  langBtn.querySelector('.cur').textContent = !p
    ? '→ '+(LANG_NAMES[langs[0]]||langs[0]||'')
    : (LANG_NAMES[activeSrc]||activeSrc)+' → '+(LANG_NAMES[otherSide(activeSrc)]||'');
  // The same as codes, for a ribbon folded to its narrowest (fitRibbon).
  const up=c=>(c||'').toUpperCase();
  langBtn.querySelector('.cur-s').textContent = !p ? '→ '+up(langs[0])
    : up(activeSrc)+' → '+up(otherSide(activeSrc));
  // Dotted underline = "this moved on its own and may move again".
  langBtn.classList.toggle('autodir', !!p && autoFlip);
  langBtn.title = !p
    ? 'Translating everything into '+(LANG_NAMES[langs[0]]||langs[0])
      +'. Tick a second language for a bilingual service.'
    : 'Bilingual: '+p.map(c=>LANG_NAMES[c]||c).join(' and ')+'. Currently hearing '
      +(LANG_NAMES[activeSrc]||activeSrc)+' and translating into '
      +(LANG_NAMES[otherSide(activeSrc)]||otherSide(activeSrc))
      +(autoFlip ? ' — Auto is following the speaker, so this can change by itself.'
                 : ' — direction is manual; press Swap to change it, or Auto to follow the speaker.');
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
    if(ok && caps.tts && !voiceCan(code)) tags.push(['no voice',voiceName()+' cannot speak it: captions only.']);
    const t=el.querySelector('.tags');
    t.innerHTML='';
    for(const [txt,tip] of tags){ const s=document.createElement('span'); s.className='tag'; s.textContent=txt; s.title=tip; t.appendChild(s); }
    el.title=ok ? (star ? 'Not supported by Soniox: translated by the Model, one-way (no bilingual pair, no Decision Router).' : '') : (modelSel.value==='none-fast'?'none, fast':modelSel.value)+' does not write it well enough for the screen. '
      +'Captioned by: '+(modelsFor(code).join(', ')||'no Model yet')+'.';
  }
  const note=langMenu.querySelector('.starnote');
  if(note) note.hidden=!stars;
  // A Model that cannot write a picked language is greyed out, as is one with no key.
  for(const o of modelSel.options) o.disabled=!keyFor(o.value) || !modelFits(o.value);
  swapBtn.disabled=!p; autoBtn.disabled=!p;
  autoBtn.classList.toggle('on',autoFlip&&!!p);
  autoBtn.setAttribute('aria-pressed',autoFlip?'true':'false');
  swapBtn.title=p ? 'Swap the spoken language (now '+(LANG_NAMES[activeSrc]||activeSrc)+').'
      +(autoFlip?' This turns Auto off.':'')
      : 'Tick a second language to swap direction.';
  autoBtn.title=!p ? 'Tick a second language to follow the speaker.'
    : autoFlip ? 'Auto: Áron flips the direction when the speaker changes language. Tap to turn it off.'
    : 'Auto is off: only Swap flips the direction. Tap to follow the speaker again.';
}
export function buildLangMenu(){
  langMenu.innerHTML='<div class="hint">Tick one to translate everything into it. '
                    +'Tick two for a bilingual service.</div>';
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
    // 'change', not 'click': see the note above buildLangMenu. Never call
    // preventDefault here -- reverting the box after renderLangUI has set it is
    // exactly the desync this replaced.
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
swapBtn.addEventListener('click',swapDirection);
autoBtn.addEventListener('click',()=>{
  setAutoFlip(!autoFlip);
  log('info','direction tracking '+(autoFlip?'AUTO — follows the speaker':'MANUAL — swap only'));
});
// Build the source/target language menus from /caps. Source includes "auto"
// (default); target is the curated TTS-safe list only. Restores any persisted
// pick if it's still valid, else falls back to the default.
export function buildLangMenus(){
  const want=(langBtn.dataset.want||'').split(',').filter(Boolean);
  let valid=want.filter(c=>caps.target_languages.includes(c)).slice(0,MAX_LANGS);
  if(valid.length===2 && !valid.every(heardLang)) valid=valid.slice(-1);
  langs = valid.length ? valid : [caps.target_languages.includes('en') ? 'en'
                                  : (caps.target_languages[0]||'en')];
  if(!langs.includes(activeSrc)) activeSrc=langs[0];
  buildLangMenu();
}
