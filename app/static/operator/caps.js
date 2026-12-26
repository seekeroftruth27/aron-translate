// What the server offers (/caps): languages, models, voices and outputs. loadCaps fills the
// menus while the channel connects.
import {$, elWrap, statusEl, sxModelSel, ttsProv} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderServices} from './lights.js';
import {buildLangMenus} from './languages.js';
import {reflectKnobs, reflectSpeak, renderEars, renderStrip, syncEarsUI,
        syncRouterUI, takeSettings} from './settings.js';
import {listening, renderRecognizer} from './listen.js';
import {renderRec} from './recording.js';
import {renderLinesSeg, wallLines, wireLinesStop} from './outputs.js';
import {first, takeAudioMime} from './player.js';

export let caps={languages:{}, target_languages:[], tts:false, stt:false, stt_stream:false, openai:false, publish:false};
export let LANG_NAMES={};   // code -> display name, built from caps.languages
export const listed=a=>a.slice(0,-1).join(', ')+(a.length>1?' and ':'')+(a.at(-1)||'');   // English, Romanian and Spanish
export async function loadCaps(){
  try{ caps=await (await fetch('/caps?view=operator')).json(); }
  catch{ caps={languages:{auto:'Auto-detect',en:'English'}, target_languages:['en'], tts:false, stt:true, stt_stream:true, openai:false, xai:false, gemini:false}; }   // no answer: Start still tries the stream
  LANG_NAMES=caps.languages||{};
  chan.open();   // socket events run after this synchronous setup finishes
  renderEars(); syncEarsUI();
  elWrap.classList.toggle('hide', !caps.tts);
  reflectKnobs();                                  // Sentence wait starts at the server's delay
  // The Lines stops are 2 and 3. A CT_PROJECTOR_LINES outside those (1, 4, 5…)
  // gets a stop of its own rather than being rounded to 2 or 3 -- the lines are
  // sent with every pace, so a rounded value would override the .env setting.
  if(caps.projector_lines!=null){
    const n=Math.max(1, Math.min(12, Math.round(+caps.projector_lines)||3));
    if(![...wallLines.options].some(o=>+o.value===n)){
      const label=n+(n===1?' line':' lines'), seg=$('linesSeg');
      wallLines.add(new Option(label, String(n)),
                    [...wallLines.options].find(o=>+o.value>n)||null);
      const b=document.createElement('button');
      b.type='button'; b.dataset.v=String(n); b.textContent=label; wireLinesStop(b);
      seg.insertBefore(b, [...seg.querySelectorAll('button')].find(x=>+x.dataset.v>n)||null);
      seg.classList.replace('two','three');
    }
    if(!wallLines.dataset.saved) wallLines.value=String(n);
  }

  $('askWrap').classList.toggle('hide', !caps.publish);
  $('routerWrap').classList.toggle('hide', !caps.router);
  // Recognizer: the server's choices; a saved pick it no longer offers falls back
  // to its default. With one there is nothing to pick, and it is named all the same.
  const sxms=caps.soniox_models||[];
  sxModelSel.innerHTML='';
  for(const m of sxms){ const o=document.createElement('option'); o.value=o.textContent=m; sxModelSel.appendChild(o); }
  sxModelSel.value=sxms.includes(sxModelSel.dataset.want) ? sxModelSel.dataset.want : (caps.soniox_model||sxms[0]||'');
  renderRecognizer();
  // Take the audio container from the server rather than assuming one, and
  // decide up front whether this browser can play it through MediaSource.
  takeAudioMime(caps.audio_mime);
  const recWrap=$('recWrap');
  if(recWrap) recWrap.classList.toggle('hide', !(caps.record && caps.tts));
  if(caps.record){
    renderRec({enabled:caps.record_on, autosave:caps.record_autosave, clips:0, seconds:0});
  }
  if(caps.initial_settings) takeSettings(caps.initial_settings);
  else syncRouterUI(false);
  buildLangMenus();
  log('info',`caps — stt:${!!caps.stt} stream:${!!caps.stt_stream} tts:${!!caps.tts}`+
             `${caps.tts?' audio:'+first.AU.mime+(first.fallbackMode?' (clips)':' (streamed)'):''}`+
             `${caps.tts?' via '+(caps.tts_providers||[]).map(p=>p.id).join('/')+' (using '+ttsProv.value+')':''}`+
             ` langs:${Object.keys(LANG_NAMES).length}`);
  if(!listening) statusEl.textContent='';
  reflectSpeak();         // the ribbon's Speak button, now caps.tts is known
  renderLinesSeg(); renderStrip();
  renderServices();
}
