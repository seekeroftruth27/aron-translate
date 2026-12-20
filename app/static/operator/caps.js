// What the server offers (/caps): languages, models, voices and outputs. loadCaps fills the
// menus while the channel connects.
import {$, elWrap, ppWrap, statusEl, sxModelSel, ttsProv, webWrap} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderStageModels} from './lights.js';
import {buildLangMenus} from './languages.js';
import {reflectKnobs, reflectSpeak, renderEars, renderStrip, syncEarsUI,
        syncRouterUI, takeSettings} from './settings.js';
import {listening, SX_MODEL_HELP, syncSxModelHelp} from './listen.js';
import {renderRec} from './recording.js';
import {renderLinesSeg, wallLines, wireLinesStop} from './outputs.js';
import {AU, fallbackMode, takeAudioMime} from './player.js';

export let caps={languages:{}, target_languages:[], tts:false, stt:false, stt_stream:false, openai:false, publish:false};
export let LANG_NAMES={};   // code -> display name, built from caps.languages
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

  // External caption streaming is only offered when the server has a relay
  // configured: each language's tag says whether it goes there (lanes.js).
  webWrap.classList.toggle('hide', !caps.publish);
  $('askWrap').classList.toggle('hide', !caps.publish);
  // ProPresenter projection, same deal: only offered when the server has it
  // configured, and the last choice is remembered.
  ppWrap.classList.toggle('hide', !caps.propresenter);
  $('routerWrap').classList.toggle('hide', !caps.router);
  // Recognizer: the server's choices; a saved pick it no longer offers falls back
  // to its default. One choice = nothing to pick, so no row.
  const sxms=caps.soniox_models||[];
  sxModelSel.innerHTML='';
  for(const m of sxms){ const o=document.createElement('option'); o.value=m; o.textContent=m; o.title=SX_MODEL_HELP[m]||''; sxModelSel.appendChild(o); }
  sxModelSel.value=sxms.includes(sxModelSel.dataset.want) ? sxModelSel.dataset.want : (caps.soniox_model||sxms[0]||'');
  $('sxModelWrap').classList.toggle('hide', !caps.stt_stream || sxms.length<2);
  syncSxModelHelp();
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
             `${caps.tts?' audio:'+AU.mime+(fallbackMode?' (clips)':' (streamed)'):''}`+
             `${caps.tts?' via '+(caps.tts_providers||[]).map(p=>p.id).join('/')+' (using '+ttsProv.value+')':''}`+
             ` langs:${Object.keys(LANG_NAMES).length}`);
  if(!listening) statusEl.textContent='';
  reflectSpeak();         // the ribbon's Speak button, now caps.tts is known
  renderLinesSeg(); renderStrip();
  renderStageModels();    // name and light the header's lights for this config
}
