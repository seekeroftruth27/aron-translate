// The service's languages and their direction: one language, a pair, or up to five at once;
// which is being spoken, and Swap and Auto. Each language is a tag beside the transcript
// (lanes.js); the + under the tags opens this module's menu.
import {$, autoBtn, langBtn, langMenu, modelSel, swapBtn, ttsBox} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps, LANG_NAMES} from './caps.js';
import {saveSettings, syncRouterUI} from './settings.js';
import {engineOurs, layLanes} from './transcript.js';
import {wallBandsFollow} from './outputs.js';
import {elModelId, ttsProvider} from './voice.js';
import {lanesFollow, renderLanes} from './lanes.js';
import {sonioxWrites} from './lights.js';

// ---- the service's languages ----------------------------------------------
// ONE control, and the NUMBER TICKED is the mode:
//   one language  -- translate anything spoken into that language. Soniox gets
//                    no hint and identifies the source itself, which is what
//                    covers a visiting speaker in a language nobody predicted.
//   two languages -- a bilingual service. Both go to Soniox as hints, and each
//                    unit is translated into whichever of the two is NOT being
//                    spoken. Direction is tracked by activeSrc below.
//   three to five -- the room's languages: whatever is heard is translated into
//                    all the others at once, each by a translator of its own
//                    (the Model, aron/pipeline/pump.py), or under none, fast
//                    and the Router by a Soniox stream of its own (sxlane.py).
//                    Each language after the first ticked has a band of its
//                    own on the wall; the band of the one being spoken carries
//                    the first ticked (bandsFor).
// There is deliberately no separate "source" picker any more: Soniox identifies
// the source language perfectly well on its own, so asking the operator to name
// it was friction that bought nothing.
// The lists from /caps (scripts/languages.py): model_languages is what each
// translator can caption, as measured (validation/results/2026-10-25-caption-
// languages); "none-fast" is Soniox's own 60, and a model not measured gets
// "default", the 29 every translator has written since launch.
// heard_languages is what Soniox hears, so only these can be the language
// spoken. A caption-only language joins the others all the same: the Model
// translates into it, and it is never the one spoken (Swap passes it by). The
// Router starts from Soniox's translation, so with one it needs three languages
// or more (a stream each for the others, sxlane.py). voice_languages is what
// each voice can say: a language the voice cannot say is shown and not spoken.
export let langs=['en'];          // 1 to 5 codes, in the order they were ticked
// The room's home language, as the server's tongues gate last said (aron/pipeline/gate.py):
// kept for the record's settings and the next stream's hello.
export let homeLang=localStorage.getItem('ct_home_lang')||'';
const MAX_LANGS=5;
export function sessionPair(){ return langs.length===2 ? langs.slice() : null; }
export function several(){ return langs.length>=3; }
// The languages a unit spoken in `src` goes into, band by band, as the server has them
// (aron/pipeline/direction.py): each after the first ticked in its own band, but the band of
// the one spoken carries the first. With two, the other one.
export function bandsFor(src){
  if(langs.length<2) return langs.slice(0,1);
  return langs.slice(1).map(c=>c===src?langs[0]:c);
}
// An older server sends no heard_languages: everything it offers was Soniox's.
export function heardLang(c){ return !caps.heard_languages || !caps.heard_languages.length || caps.heard_languages.includes(c); }
export function allHeard(){ return langs.every(heardLang); }
// The languages that can be spoken (Soniox hears them), in the order ticked.
export function spokenLangs(){ return langs.filter(heardLang); }
function firstSpoken(){ return spokenLangs()[0] || langs[0]; }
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
function otherSide(code){ const p=sessionPair(); return p ? (code===p[0]?p[1]:p[0]) : bandsFor(code)[0]||langs[0]; }
const nameOf=c=>LANG_NAMES[c]||c;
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
// Hints for Soniox. A PAIR is worth hinting (it genuinely narrows the choice), and so are
// the room's three to five; a single language is not, because in one-way mode that language
// is the TARGET and the source could be anything -- hinting it would bias transcription
// toward the one language the speaker is least likely to be using.
export function sttHints(){ return langs.length>=2 ? spokenLangs() : []; }
// One phrasing of "what is this session doing", for every log line that says so.
export function dirLabel(){
  const p=sessionPair();
  if(several()) return langs.join('+')+' ('+activeSrc+'→'+bandsFor(activeSrc).join(',')+')';
  return p ? p[0]+'⇄'+p[1]+' ('+activeSrc+'→'+otherSide(activeSrc)+')' : 'any→'+langs[0];
}

export function setLangs(next){
  let valid=[...new Set(next)].filter(langUsable).slice(0,MAX_LANGS);
  if(valid.length>=2 && !valid.some(heardLang)) valid=valid.slice(-1);    // one of them must be one that can be spoken
  if(!valid.length) return;                       // never leave the service with no language
  const wasPair=langs.length>=2, before=langs.join(','), wasSeveral=several();
  if(wasPair && activeSrc) lastPairSrc=activeSrc;      // remember it before it can be clobbered
  const added=valid.filter(c=>!langs.includes(c));
  langs=valid;
  // Prefer the side that was last being spoken, so unticking a language and
  // putting it back returns the direction the operator had rather than the
  // pair's listed order. Falls back to the first ticked when there is nothing to
  // restore (a genuinely new pair).
  const nowPair=langs.length>=2, canRestore=nowPair && langs.includes(lastPairSrc) && heardLang(lastPairSrc);
  if(!langs.includes(activeSrc) || !heardLang(activeSrc)) activeSrc = canRestore ? lastPairSrc : firstSpoken();
  else if(nowPair && !wasPair && canRestore) activeSrc = lastPairSrc;
  if(langs.join(',')!==before){
    log('info','languages → '+langs.map(c=>LANG_NAMES[c]||c).join(several()?' + ':langs.length>1?' ⇄ ':' '));
    const mute=langs.filter(c=>!voiceCan(c));
    if(caps.tts && ttsBox.checked && mute.length)
      log('warn',mute.map(c=>LANG_NAMES[c]||c).join(', ')+': '+voiceName()+' has no voice for it — captions only');
    syncRouterUI(false);   // the Router and the Model menu follow the language
  }
  lanesFollow(added.length===1 ? added[0] : '');   // a language taken away takes its settings; one added shows
  renderLangUI();
  saveSettings();                                  // and the server is told: Soniox's streams are its to open anew
  if(wasSeveral!==several() || langs.join(',')!==before){ layLanes(); wallBandsFollow(); }   // the cells, the wall's bands
}
function toggleLang(code){
  if(langs.includes(code)){
    if(langs.length===1) return renderLangUI();   // the last one can't be unticked
                                                  // (re-render: the box is already
                                                  // clear and has to be put back)
    return setLangs(langs.filter(c=>c!==code));
  }
  // A caption-only language joins the others (captioned, never spoken). Only with none
  // that can be spoken does the newest replace the choice: nothing could be spoken.
  if(!langs.concat(code).some(heardLang)) return setLangs([code]);
  // Five at most: each is a tag, and a sixth would push one out unseen. The menu says so.
  if(langs.length>=MAX_LANGS){
    log('warn','five languages at most: remove one first (its tag\'s settings), or caption more on a second computer');
    return renderLangUI();
  }
  setLangs(langs.concat(code));
  if(langs.includes(code)){ langMenu.hidden=true; langBtn.setAttribute('aria-expanded','false'); }   // its tag shows it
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
// The source follows the speaker: Auto on, or Soniox writing the captions (it always does there).
export function follows(){ return autoFlip || sonioxWrites(); }
export function setAutoFlip(on){
  autoFlip=!!on;
  renderLangUI();
  saveSettings();
}
function swapDirection(){
  if(sonioxWrites()) return;                         // it follows the speaker by itself (the button rests)
  const p=sessionPair();
  if(several()) return nextSpoken();
  if(!p || !heardLang(otherSide(activeSrc))) return;   // the other is captioned, never spoken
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
// Three or more: Swap names the next language ticked that can be spoken as the one being spoken,
// and Auto goes off, as a swap does (the server's direction.set).
function nextAfter(code){ const s=spokenLangs(); return s[(s.indexOf(code)+1)%s.length] || code; }
function nextSpoken(){
  const next=nextAfter(activeSrc);
  if(next===activeSrc) return;
  const there=engineOurs();
  if(there) chan.cmd('direction.set',{lang:next}).catch(()=>{});
  activeSrc=next; lastPairSrc=activeSrc;
  const wasAuto=autoFlip;
  if(autoFlip){ autoFlip=false; saveSettings(); }
  if(!there) log('info','direction set → '+nameOf(activeSrc)+' → '+bandsFor(activeSrc).map(nameOf).join(', ')
      +(wasAuto?' (auto-flip off until Auto is tapped)':' (manual)'));
  renderLangUI();
}
// Button face, menu ticks, which controls are live, and the direction badge.
// Called for every change, so the bar never lags the state it describes.
export function renderLangUI(){
  const p=sessionPair();
  const many=several(), two=!!p||many, turns=two && spokenLangs().length>=2;   // turns: two or more can be spoken
  // Swap names the language being spoken; a dotted underline = "this moved on its own and may
  // move again". One language: anything spoken goes into it, and there is nothing to name.
  const spoken=$('spokenNow');
  if(spoken) spoken.textContent=two ? (activeSrc||'').toUpperCase() : '';
  swapBtn.classList.toggle('autodir', turns && follows());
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
    el.title=ok ? (star ? 'Soniox does not hear it: the Model translates into it, and it is never the language spoken.' : '') : (modelSel.value==='none-fast'?'none, fast':modelSel.value)+' does not write it well enough for the screen. '
      +'Captioned by: '+(modelsFor(code).join(', ')||'no Model yet')+'.';
    // Three or more: the one being spoken says so.
    const spoken=el.querySelector('.spoken');
    if(spoken){ spoken.hidden=!(many && on && code===activeSrc); spoken.textContent='source'; }
  }
  const note=langMenu.querySelector('.starnote');
  if(note) note.hidden=!stars;
  // A Model that cannot write a picked language is greyed out, as is one with no key.
  for(const o of modelSel.options) o.disabled=!keyFor(o.value) || !modelFits(o.value);
  // Where Soniox writes the captions the source follows the speaker by itself: Swap and Auto rest.
  const sx=turns && sonioxWrites();
  swapBtn.disabled=!turns || sx; autoBtn.disabled=!turns || sx;
  autoBtn.classList.toggle('on',follows()&&turns);
  autoBtn.setAttribute('aria-pressed',follows()?'true':'false');
  const unheard=langs.filter(c=>!heardLang(c)).map(nameOf).join(', ');
  swapBtn.title=sx ? nameOf(activeSrc)+' is being spoken. Soniox translates whatever is spoken, so this follows the speaker by itself.'
      : two && !turns ? nameOf(activeSrc)+' is being spoken. '+unheard+': captioned, never spoken (Soniox does not hear it).'
      : many ? nameOf(activeSrc)+' is being spoken. Swap names the next one ('
      +nameOf(nextAfter(activeSrc))+').'+(autoFlip?' This turns Auto off.':'')
      : p ? nameOf(activeSrc)+' is being spoken. Swap: '+nameOf(otherSide(activeSrc))+'.'
      +(autoFlip?' This turns Auto off.':'')
      : 'Add a second language (the + beside the transcript) to name the one being spoken.';
  autoBtn.title=!two ? 'Add a second language to follow the speaker.'
    : !turns ? 'Only '+nameOf(activeSrc)+' can be spoken: there is nobody to follow.'
    : sx ? 'Always on here: Soniox translates whatever is spoken, so Áron follows the speaker. With a Model and the Router off, Auto and Swap choose.'
    : autoFlip ? 'Auto: Áron follows the speaker from one language to another. Tap to turn it off.'
    : 'Auto is off: only Swap names the language being spoken. Tap to follow the speaker again.';
  renderLanes();                                    // the tags: which is spoken, which the voice says
}
export function buildLangMenu(){
  langMenu.innerHTML='<div class="hint">Each language ticked has a tag beside the transcript, with its own column, '
                    +'projector and website. One: everything spoken is translated into it. Two to five: whatever '
                    +'is spoken in one goes into the others.</div>';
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
  if(valid.length>=2 && !valid.some(heardLang)) valid=valid.slice(-1);    // as setLangs
  langs = valid.length ? valid : [caps.target_languages.includes('en') ? 'en'
                                  : (caps.target_languages[0]||'en')];
  if(!langs.includes(activeSrc) || !heardLang(activeSrc)) activeSrc=firstSpoken();
  buildLangMenu();
  layLanes(); wallBandsFollow();                    // as setLangs: the cells, the wall's bands
}
