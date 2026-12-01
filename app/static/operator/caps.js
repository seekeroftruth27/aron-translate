// What the server offers (/caps): languages, models, voices and outputs. loadCaps fills the
// menus from it, then opens the channel.
import {$, elWrap, modelSel, ppStream, ppWrap, routerBox, statusEl, sxModelSel, ttsProv, webStream, webWrap} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderStageModels} from './lights.js';
import {buildLangMenu, buildLangMenus, fitLangsToModel, keyFor} from './languages.js';
import {HEAR_MODEL, reflectKnobs, reflectSpeak, renderEars, renderStrip, syncCutLock, syncEarsUI,
        syncRouterUI} from './settings.js';
import {listening, SX_MODEL_HELP, syncSxModelHelp} from './listen.js';
import {recAutoBox, recBox, recCall, renderRec} from './recording.js';
import {castPace, renderLinesSeg, wallDwell, wallHighlight, wallLines, wireLinesStop} from './outputs.js';
import {fetchVoices, reflectTtsProvider, TTS_CHOICES, ttsProvider} from './voice.js';
import {AU, fallbackMode, takeAudioMime} from './player.js';

export let caps={languages:{}, target_languages:[], heard_languages:[], model_languages:{}, voice_languages:{}, tts:false, stt:false, stt_stream:false, openai:false, publish:false};
export let LANG_NAMES={};   // code -> display name, built from caps.languages
// xAI's line-up turns over month to month, so the Grok entries are built from
// the live catalogue in /caps rather than hardcoded here. The server has already
// dropped everything unusable: image/video and coding models, and now reasoning
// models too — their thinking lands entirely on time-to-first-word, which is the
// one latency a live caption cannot spend. So the list needs no "reasons —
// slower" warning label any more; nothing that arrives here reasons.
function buildXaiOptions(){
  for(const o of [...modelSel.options]) if(o.value.startsWith('grok-')) o.remove();
  const list=caps.xai_models||[];
  if(!list.length) return;
  const cheapest=Math.min(...list.map(m=>m.in_price||Infinity));
  for(const m of list){
    const o=document.createElement('option');
    o.value=m.id;
    const bits=[];
    if(m.in_price && cheapest && isFinite(cheapest) && m.in_price>cheapest)
      bits.push('~'+(m.in_price/cheapest).toFixed(1)+'× cost');
    o.textContent=m.id+(bits.length?' ('+bits.join(', ')+')':'');
    modelSel.appendChild(o);
  }
  // Re-apply a persisted pick now the options exist. A model that has since
  // left the catalogue must not leave the picker blank (the browser drops an
  // assignment that matches no option), so fall back to the Claude default and
  // say so -- silently translating with something the operator didn't choose
  // is worse than telling them their pick is gone.
  const want=modelSel.dataset.want;
  if(want && modelSel.value!==want){
    if([...modelSel.options].some(o=>o.value===want)) modelSel.value=want;
    else if(want.startsWith('grok-')){
      modelSel.value='claude-haiku-4-5';
      log('warn','saved model '+want+' is no longer offered by xAI — using claude-haiku-4-5');
    }
    else if(want.startsWith('gemini-') || want.startsWith('gpt-')){
      // Gemini's and OpenAI's options are static rather than catalogue-driven,
      // so this only fires when a curated id has been retired from the build
      // the operator last saved against (gpt-5-mini and gpt-5.4-nano, 2026-09-16:
      // nano got 4 of 11 STT-shaped hard cases wrong) -- same rule, same
      // visible fallback.
      modelSel.value='claude-haiku-4-5';
      log('warn','saved model '+want+' is no longer offered — using claude-haiku-4-5');
    }
  }
}
export async function loadCaps(){
  try{ caps=await (await fetch('/caps')).json(); }
  catch{ caps={languages:{auto:'Auto-detect',en:'English'}, target_languages:['en'], tts:false, stt:true, stt_stream:true, openai:false, xai:false, gemini:false}; }   // no answer: Start still tries the stream
  LANG_NAMES=caps.languages||{};
  buildLangMenus();       // populate the language pickers before anything reads their values
  // gemini-3.6-flash + audio left the menu 2026-10-29; CT_GEMINI_AUDIO=1 offers it.
  if(caps.gemini_audio && ![...modelSel.options].some(o=>o.value===HEAR_MODEL)){
    const o=new Option('gemini-3.6-flash + audio',HEAR_MODEL);
    o.title='Also hears each line\'s audio, to catch mis-heard words. Falls back to gpt-6-sol on the text if slow.';
    modelSel.appendChild(o);
  }
  buildXaiOptions();      // inject the live xAI catalogue before the disable pass below
  // Each provider's options need its key server-side; without it they are
  // greyed out, and a pick with no key behind it falls to the first model that
  // has one -- or to none, fast (Soniox's own translation) with a Soniox key alone.
  for(const o of modelSel.options) o.disabled=!keyFor(o.value);
  if(!keyFor(modelSel.value)){
    const fb=['claude-haiku-4-5','gpt-6-sol-fast','gemini-3.8-flash','none-fast'].find(keyFor);
    log('info','no key for '+modelSel.value+' -- translating with '+fb);
    modelSel.value=fb;
  }
  fitLangsToModel();   // a saved language the (fallback) Model cannot write
  buildLangMenu();
  renderEars(); syncEarsUI();
  elWrap.classList.toggle('hide', !caps.tts);
  reflectKnobs();                                  // Sentence wait starts at the server's delay
  // The line hold defaults to the server's CT_PROJECTOR_DWELL_MS until the
  // operator has chosen one here; either way the store learns the pace now, so
  // a projector opened later (or on another machine) starts with it.
  if(!wallDwell.dataset.saved && caps.projector_dwell!=null){
    const d=+caps.projector_dwell||0; wallDwell.value = d<=0?'0' : d<=750?'500' : '1000';
  }
  if(!wallHighlight.dataset.saved && caps.projector_highlight!=null){
    const h=+caps.projector_highlight||12; wallHighlight.value = h>=4 ? '12' : String(Math.max(1,Math.min(3,h)));
  }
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
  castPace();
  // External caption streaming is only offered when the server has a relay
  // configured; remember the operator's last choice across restarts.
  webWrap.classList.toggle('hide', !caps.publish);
  if(caps.publish && localStorage.getItem('ct_webstream')==='1') webStream.checked=true;
  // ProPresenter projection, same deal: only offered when the server has it
  // configured, and the last choice is remembered.
  ppWrap.classList.toggle('hide', !caps.propresenter);
  if(caps.propresenter && localStorage.getItem('ct_ppstream')==='1') ppStream.checked=true;
  // Router: offered when the server can reach OpenAI's Decisions API.
  $('routerWrap').classList.toggle('hide', !caps.router);
  $('routerHelp').textContent='Shows Soniox’s translation at once; '+(caps.router_model||'gpt-6-luna')
                              +' sends doubtful lines to the model.';
  routerBox.checked = !!caps.router && localStorage.getItem('ct_router')==='1';
  syncRouterUI();
  syncCutLock();
  // Recognizer: the server's choices; a saved pick it no longer offers falls back
  // to its default. One choice = nothing to pick, so no row.
  const sxms=caps.soniox_models||[];
  sxModelSel.innerHTML='';
  for(const m of sxms){ const o=document.createElement('option'); o.value=m; o.textContent=m; o.title=SX_MODEL_HELP[m]||''; sxModelSel.appendChild(o); }
  sxModelSel.value=sxms.includes(sxModelSel.dataset.want) ? sxModelSel.dataset.want : (caps.soniox_model||sxms[0]||'');
  $('sxModelWrap').classList.toggle('hide', !caps.stt_stream || sxms.length<2);
  syncSxModelHelp();
  // Offer only backends the server actually has a key for, so a provider that
  // can't speak never appears in the picker.
  const provs=(caps.tts_providers||[]).map(p=>p.id);
  const choices=Object.keys(TTS_CHOICES).filter(k=>provs.includes(k==='soniox'?'soniox':'elevenlabs'));
  ttsProv.innerHTML='';
  for(const k of choices){ const o=document.createElement('option'); o.value=k; o.textContent=TTS_CHOICES[k]; ttsProv.appendChild(o); }
  const wantProv=ttsProv.dataset.want||'';
  ttsProv.value = choices.includes(wantProv) ? wantProv
                : caps.tts_provider==='soniox' && choices.includes('soniox') ? 'soniox'
                : choices.includes('eleven_v4_turbo') ? 'eleven_v4_turbo' : (choices[0]||'');
  // With one choice there's nothing to pick; keep it selected but drop the
  // control rather than showing a one-item menu.
  const provWrap=$('ttsProvWrap'); if(provWrap) provWrap.style.display = choices.length>1 ? '' : 'none';
  // Take the audio container from the server rather than assuming one, and
  // decide up front whether this browser can play it through MediaSource.
  takeAudioMime(caps.audio_mime);
  if(caps.tts){ fetchVoices(ttsProvider()); reflectTtsProvider(); }
  // Recording follows the server's startup default (CT_RECORD / CT_RECORD_AUTOSAVE),
  // then the operator's own last choice if there is one -- pushed back to the
  // server, since the buffer, not this tab, is what has to obey it.
  const recWrap=$('recWrap');
  if(recWrap) recWrap.classList.toggle('hide', !(caps.record && caps.tts));
  if(caps.record){
    renderRec({enabled:caps.record_on, autosave:caps.record_autosave, clips:0, seconds:0});
    const wantRec=recBox.dataset.want, wantAuto=recAutoBox.dataset.want;
    if(wantRec!=null && (wantRec==='1')!==!!caps.record_on) recCall(wantRec==='1'?'on':'off');
    if(wantAuto!=null && (wantAuto==='1')!==!!caps.record_autosave)
      recCall(wantAuto==='1'?'autosave_on':'autosave_off');
  }
  log('info',`caps — stt:${!!caps.stt} stream:${!!caps.stt_stream} tts:${!!caps.tts}`+
             `${caps.tts?' audio:'+AU.mime+(fallbackMode?' (clips)':' (streamed)'):''}`+
             `${caps.tts?' via '+provs.join('/')+' (using '+ttsProv.value+')':''}`+
             ` langs:${Object.keys(LANG_NAMES).length}`);
  if(!listening) statusEl.textContent='';
  reflectSpeak();         // the ribbon's Speak button, now caps.tts is known
  renderLinesSeg(); renderStrip();
  renderStageModels();    // name and light the header's lights for this config
  chan.open();
}
