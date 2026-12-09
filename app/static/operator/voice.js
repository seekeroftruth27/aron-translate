// The voice: which service and model speak, the voices on offer, and the soundcheck capture
// that clones the speaker.
import {$, cloneAccent, cloneCapture, cloneDel, cloneMsgBox, cloneStrength, cloneTest, deviceSel, elVoice,
        exprTags, speedEl, sxVoice, ttsProv, voiceFit} from './dom.js';
import {log} from './diag.js';
import {clearLocal, localIssue} from './health.js';
import {caps, LANG_NAMES} from './caps.js';
import {langs, renderLangUI} from './languages.js';
import {renderStrip, saveSettings, settingsFilled} from './settings.js';
import {playB64} from './transcript.js';
import {clauseMode, voiceLag} from './player.js';
import {matchOn, printOfClip, reflectMatch, savePrint, voicesChanged, vpState} from './speaker.js';

// One Speech menu names the service and its model together: 'soniox' (Soniox
// v2), 'eleven_v4' or 'eleven_v4_turbo'. The older ElevenLabs models left it
// 2026-10-28; the prices are on the website now, not in the menu.
export const TTS_CHOICES={soniox:'Soniox v2', eleven_v4:'ElevenLabs v4', eleven_v4_turbo:'ElevenLabs v4 Turbo'};
export function ttsProvider(){ return ttsProv.value==='soniox' ? 'soniox' : 'elevenlabs'; }
export function elModelId(){ return ttsProv.value.startsWith('eleven_') ? ttsProv.value : 'eleven_v4_turbo'; }
export function sxModelId(){ return caps.sx_tts_model||'tts-rt-v2'; }
// Stream, Expression, Stability and Tighten pauses are set in .env (CT_EL_STREAM,
// CT_EL_EXPRESSION, CT_EL_STABILITY, CT_SX_TIGHTEN); /caps reports them. Eleven
// v4 and v4 Turbo take no other knob, so Speed is Soniox's alone.
function sxSettings(){ return {speed:speedEl.value/100}; }
// The per-request TTS block, identical for the live stream and for Replay so
// a replayed line is spoken exactly the way the live one was.
export function ttsParams(){
  return {tts_provider:ttsProvider(),
          vs:{}, el_voice:elVoice.value, el_model:elModelId(),
          // the continuous voice (Stream): how far behind the captions it is, so
          // the server can hold sentences for more context while the room is
          // still hearing older audio
          voice_lag:+voiceLag().toFixed(2),
          // the clauses voice: a delivery tag per sentence (Settings › Voice), opt-in
          voice_tags:!!(exprTags&&exprTags.checked),
          // the clauses voice far behind him: Settings › Voice › When behind (aron/tts.py _fit)
          voice_fit:voiceFitMode(),
          // Settings › Voice › Voiceprint match: a captured speaker's lines in his voice (aron/speaker.py)
          voiceprint_match:matchOn(),
          sx:sxSettings(), sx_voice:sxVoice.value, sx_model:sxModelId()};
}
// Settings › Voice › When behind, as the server's keys allow it (caps.voice_fit): shortening needs
// an Anthropic key (Sonnet) or an OpenAI one (Terra); leaving out what matters least needs Luna's
// (OpenAI). Without them the choice falls back a step, and the help line says so.
export function voiceFitMode(){
  const want=voiceFit?voiceFit.value:'condense', f=caps.voice_fit||{};
  if(want==='condense'&&f.shorten) return 'condense';
  if((want==='condense'||want==='luna')&&f.luna) return 'luna';
  return 'late';
}
export function reflectFit(){
  if(!voiceFit) return;
  const f=caps.voice_fit||{}, opt=v=>voiceFit.querySelector('option[value="'+v+'"]');
  opt('condense').disabled=!f.shorten; opt('luna').disabled=!f.luna;
  const m=voiceFitMode(), help=$('fitHelp');
  if(!help) return;
  help.textContent=(m==='condense'?(f.luna?'Long sentences said shorter past 6 s behind; past 12 s, what matters least left out.'
                                         :'Long sentences said shorter past 6 s behind; nothing left out before 30 s (no OpenAI key).')
                   :m==='luna'?'Past 12 s behind, what matters least is left out.'
                   :'A sentence 30 s late is left out, whatever it says.')
    +(m!==voiceFit.value?' The choice needs '+(voiceFit.value==='luna'||f.shorten?'an OpenAI key.':'an Anthropic or OpenAI key.'):'');
}
// Only one backend's controls are meaningful at a time, and the two parameter
// sets genuinely aren't equivalent -- showing both would imply a mapping that
// doesn't exist -- so hide whichever isn't in play.
export function reflectTtsProvider(){
  const sx = ttsProvider()==='soniox';
  renderLangUI();   // the "no voice" marks follow the voice and its model
  const clone=(caps.voice_clone_providers||[]).includes(ttsProvider());
  // The accent pass is an ElevenLabs capability, not a universal one -- Soniox
  // clones are the speaker exactly as captured -- so its controls appear only
  // where they mean something rather than sitting greyed out.
  const accent=clone && (caps.voice_clone_accent||[]).includes(ttsProvider());
  // Expression tags: the clauses voice only (ElevenLabs or Soniox), and only with a model to choose them.
  const expr=clauseMode() && (caps.voice_director||'off')!=='off';
  for(const [id,on] of [['elVoiceWrap',!sx],['speedWrap',sx],['delayWrap',clauseMode()],['steadyWrap',clauseMode()],['fitWrap',clauseMode()],['sxVoiceWrap',sx],['exprWrap',expr],
                        ['cloneWrap',clone],
                        ['cloneAccentWrap',accent],['cloneStrengthWrap',accent&&cloneAccent.checked]]){
    const el=$(id); if(el) el.style.display = on ? '' : 'none';
  }
  if(clone){ reflectCloneButtons(); cloneMsg(''); }
  syncCloneNest();
  reflectMatch();
  if(sx && !sxVoice.options.length) fetchVoices('soniox');
  if(!sx && elVoice.options.length<=1) fetchVoices('elevenlabs');
  reflectFit();
}
// ---- soundcheck voice capture (voice cloning) -----------------------------
// Deliberately an explicit pre-service step, not something that happens to
// whoever is talking: a capture reproduces pace, accent and breathing, so it
// wants one clean take of one consenting speaker. Kept out of the live path
// entirely -- nothing here runs during a service.
//
// Both backends clone, but they are not the same offer. Soniox gives you the
// speaker exactly as recorded, accent included. ElevenLabs can additionally
// remix the clone towards native pronunciation in the target language, which is
// what you want for a service translating INTO that language -- the voice stays
// the speaker's, the accent stops being theirs.
const CLONE_SECS=30;             // long enough for a good capture, well under Soniox's 120s ceiling
let cloneRec=null;               // {stop()} once the recorder is actually running
// Separate from cloneRec because the button flips to "Stop" before the mic and
// worklet have finished starting; without this, a fast second click would fall
// through and open a SECOND capture rather than stopping the first.
let cloneBusy=false;
export function cloneMsg(t,warn){ cloneMsgBox.textContent=t||''; cloneMsgBox.style.color=warn?'var(--warn)':''; syncCloneNest(); }
// The box under Capture holds the accent pass (ElevenLabs), Test and Delete (a
// captured voice is picked) and the capture's messages; with none of those to
// show it is not shown at all.
function syncCloneNest(){
  const shown=el=>!!el && el.style.display!=='none';
  $('cloneNest').hidden=!(shown($('cloneAccentWrap')) || shown(cloneTest) || cloneMsgBox.textContent);
}
// Whichever backend's voice picker is live -- capture, Test and Delete all act
// on the voice that would actually be spoken with.
export function voiceSel(){ return ttsProvider()==='soniox' ? sxVoice : elVoice; }
function selectedCloneId(){
  const o=voiceSel().selectedOptions[0];
  return (o && o.dataset.cloned==='1') ? o.value : '';
}
// Test/Delete only mean anything for a captured voice, so they follow the pick.
export function reflectCloneButtons(){
  const on=!!selectedCloneId(), busy=cloneBusy;
  cloneTest.style.display=on?'':'none';
  cloneDel.style.display=on?'':'none';
  cloneTest.disabled=busy; cloneDel.disabled=busy;
  syncCloneNest();
}
// Record `secs` of mono audio from the selected input, at the device's own rate.
// Same constraints as the live capture (no AGC/echo/noise processing) so the
// captured voice matches what the room mic actually sounds like. onTick(seconds, peak so far,
// this block's peak); ctl.stop() ends it early with what it has (Learn's Stop).
export function captureClip(secs,onTick,ctl){
  return new Promise(async(resolve,reject)=>{
    let stream,ctx;
    const cleanup=()=>{ try{ctx&&ctx.close();}catch{} try{stream&&stream.getTracks().forEach(t=>t.stop());}catch{} };
    try{
      const id=deviceSel.value;
      stream=await navigator.mediaDevices.getUserMedia({audio:{
        deviceId:id?{exact:id}:undefined, channelCount:1,
        echoCancellation:false, noiseSuppression:false, autoGainControl:false}});
      ctx=new (window.AudioContext||window.webkitAudioContext)();
      if(ctx.state==='suspended') await ctx.resume();
      await ctx.audioWorklet.addModule('/static/operator/pcm-tap.js');
      const node=new AudioWorkletNode(ctx,'pcm-tap');
      ctx.createMediaStreamSource(stream).connect(node);
      const sink=ctx.createGain(); sink.gain.value=0; node.connect(sink).connect(ctx.destination);
      const rate=ctx.sampleRate, want=Math.round(secs*rate), chunks=[]; let got=0, peak=0, done=false;
      const finish=()=>{
        if(done) return; done=true; cleanup();
        const out=new Float32Array(got); let o=0;
        for(const c of chunks){ out.set(c.subarray(0,Math.min(c.length,got-o)),o); o+=c.length; if(o>=got) break; }
        resolve({samples:out,rate,seconds:got/rate,peak});
      };
      node.port.onmessage=e=>{
        if(done) return;
        chunks.push(e.data); got+=e.data.length;
        let cp=0;
        for(let i=0;i<e.data.length;i+=16){ const v=Math.abs(e.data[i]); if(v>cp) cp=v; }
        if(cp>peak) peak=cp;
        onTick && onTick(got/rate, peak, cp);
        if(got>=want) finish();
      };
      if(ctl){ ctl.stop=finish; if(ctl.stopped) finish(); } else cloneRec={stop:finish};
    }catch(err){ cleanup(); reject(err); }
  });
}
export async function startVoiceCapture(){
  if(cloneBusy){ cloneRec && cloneRec.stop(); return; }   // second click = stop early
  cloneBusy=true; cloneMsg('');
  cloneCapture.classList.add('on'); cloneCapture.querySelector('span').textContent='Stop';
  const reset=()=>{ cloneRec=null; cloneBusy=false;
                    cloneCapture.classList.remove('on'); cloneCapture.querySelector('span').textContent='Capture'; };
  let clip;
  try{
    clip=await captureClip(CLONE_SECS,(t)=>{
      cloneMsg(`recording… ${Math.max(0,CLONE_SECS-t).toFixed(0)}s left — speak normally`);
    });
  }catch(err){
    reset(); cloneMsg('mic error: '+(err&&err.message||err),true); return;
  }
  reset();
  // Too short or near-silent produces a voice that sounds nothing like the
  // speaker, and still costs one of the 20 slots -- refuse before uploading.
  if(clip.seconds<5){ cloneMsg(`only ${clip.seconds.toFixed(1)}s captured — needs at least 5s`,true); return; }
  if(clip.peak<0.02){ cloneMsg('almost silent — check the input device and level',true); return; }
  // Its voiceprint, from the same take (Voiceprint match, speaker.js). A take that is mostly a
  // song or a quiet room has too little of him in it, and a clone of it would not sound like him
  // either (2026-12-06 19:26: half the take was the band).
  let vp=null;
  if(vpState==='ready'){
    cloneMsg('checking the take…');
    try{ vp=await printOfClip(clip.samples,clip.rate); }catch(err){ log('warn','voiceprint: '+err.message); }
    if(vp && !vp.print){
      cloneMsg(`only ${Math.round(vp.speech_s)} s of speech in the ${Math.round(vp.of_s)} s take (music or quiet) — take it again while he speaks`,true);
      return;
    }
  }
  // Named after the take, not before it, so only a take worth keeping is named.
  const name=(prompt('Name this captured voice (e.g. the speaker’s name):','')||'').trim();
  if(!name){ cloneMsg('discarded'); return; }
  const prov=ttsProvider();
  // The accent pass needs to know WHICH language to sound native in, and that
  // is the target language this service is being translated into.
  const accent=(prov!=='soniox' && cloneAccent.checked && langs && langs.length) ? langs[0] : '';
  const q='/voice-clone?provider='+encodeURIComponent(prov)+'&name='+encodeURIComponent(name)
        + (accent ? '&accent='+encodeURIComponent(accent)+'&strength='+encodeURIComponent(cloneStrength.value) : '');
  cloneMsg(accent ? `uploading ${clip.seconds.toFixed(0)}s, then remixing the accent — this takes a minute…`
                  : `uploading ${clip.seconds.toFixed(0)}s…`);
  cloneCapture.disabled=true;
  try{
    const blob=encodeWAV(clip.samples,clip.rate);
    const r=await fetch(q,{method:'POST',headers:{'Content-Type':'audio/wav'},body:blob});
    const d=await r.json();
    if(!r.ok || d.error){ cloneMsg(d.error||('HTTP '+r.status),true); log('warn','voice capture: '+(d.error||r.status)); return; }
    if(vp && vp.print){                           // a speaker in the table, in this voice, named by the date
      try{ await savePrint(vp,'capture',{[prov]:d.voice_id}); }
      catch(err){ log('warn','voiceprint not kept: '+err.message); }
    }
    const sel=voiceSel();
    sel.dataset.want=d.voice_id;                   // select it once the list reloads
    await fetchVoices(prov,true);
    reflectCloneButtons(); saveSettings();
    // The clone can succeed while the accent pass doesn't. That still leaves a
    // usable voice, so it isn't an error -- but the operator has to know the
    // voice they are about to use kept the speaker's accent.
    if(d.warning){ cloneMsg('captured, but '+d.warning,true); log('warn','voice capture: '+d.warning); }
    else{ cloneMsg('captured — press Test to hear it'); log('info','voice captured: '+d.name); }
  }catch(err){ cloneMsg('upload failed: '+err.message,true); }
  finally{ cloneCapture.disabled=false; }
}
export async function testCapturedVoice(){
  const id=selectedCloneId(); if(!id) return;
  const lang=(langs&&langs.length?langs[0]:'en');
  const LINE={en:'Grace and peace to you from God our Father.',
              ro:'Har și pace vouă de la Dumnezeu, Tatăl nostru.',
              es:'Gracia y paz a vosotros de parte de Dios nuestro Padre.'};
  cloneTest.disabled=true; cloneMsg('speaking a test line…');
  try{
    const r=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({text:LINE[lang]||LINE.en,target_lang:lang,...ttsParams()})});
    const d=await r.json();
    if(d.audio){ playB64(d.audio,d.mime); cloneMsg('played in '+(LANG_NAMES[lang]||lang)); }
    else cloneMsg(d.error||'no audio',true);
  }catch(err){ cloneMsg('test failed: '+err.message,true); }
  finally{ cloneTest.disabled=false; }
}
export async function deleteCapturedVoice(){
  const id=selectedCloneId(); if(!id) return;
  const sel=voiceSel();
  const label=sel.selectedOptions[0].textContent;
  if(!confirm('Delete the captured voice "'+label+'"? This cannot be undone.')) return;
  cloneDel.disabled=true; cloneMsg('deleting…');
  try{
    const r=await fetch('/voice-clone/'+encodeURIComponent(id)
                        +'?provider='+encodeURIComponent(ttsProvider()),{method:'DELETE'});
    const d=await r.json();
    if(!r.ok || d.error){ cloneMsg(d.error||('HTTP '+r.status),true); return; }
    sel.dataset.want='';
    await fetchVoices(ttsProvider(),true);
    reflectCloneButtons(); saveSettings();
    cloneMsg('deleted');
    log('info','captured voice deleted');
  }catch(err){ cloneMsg('delete failed: '+err.message,true); }
  finally{ cloneDel.disabled=false; }
}
// A list that failed (Soniox's built-in voices, while its captures listed) is said, on the health
// light, and asked for again every 20 s; until then the picker keeps what it had, if it had more.
const listRetry={};
function listTrouble(provider,err){
  const key='voices.'+provider, who=provider==='soniox'?'Soniox':'ElevenLabs';
  clearTimeout(listRetry[provider]); listRetry[provider]=null;
  if(!err||/^no .* key$/.test(err)){ clearLocal(key); return; }
  localIssue(key,'warn','Could not list the '+who+' voices ('+err+')',
             'Only the voices it could list are offered, and Default may not be the usual one. Áron asks again every 20 s; check this computer’s internet connection.');
  log('warn',who+' voices could not be listed: '+err+' — asking again in 20 s');
  listRetry[provider]=setTimeout(()=>fetchVoices(provider),20000);
}
export async function fetchVoices(provider,chosen){       // chosen: the operator just made this pick
  const sx = provider==='soniox';
  const sel = sx ? sxVoice : elVoice;
  let d; try{ d=await (await fetch('/voices'+(sx?'?provider=soniox':''))).json(); }catch{ return; }
  listTrouble(provider,d.error);
  const vs=d.voices||[];
  if(d.error && vs.length<sel.options.length-(sx?0:1)) return;   // a part of the list: keep the whole one had
  if(!sx) nameDefault(sel.options[0],d);
  if(!vs.length) return;   // scoped key / none -> keep whatever's already there
  // ElevenLabs keeps its "Default" entry; Soniox always names one.
  while(sel.options.length>(sx?0:1)) sel.remove(sx?0:1);
  for(const v of vs){
    const o=document.createElement('option'); o.value=v.voice_id;
    // Captured voices are marked so the Test/Delete controls can follow the
    // pick, and prefixed so they read as distinct from Soniox's own roster.
    o.textContent=(v.cloned?'◉ ':'')+v.name;
    if(v.cloned) o.dataset.cloned='1';
    if(v.description) o.title=v.description;
    sel.appendChild(o);
  }
  sel.value=sel.dataset.want||'';                      // restore the saved pick if it still exists
  if(sx && !sel.value) sel.selectedIndex=0;            // no "Default" to fall back to
  reflectCloneButtons();     // both rosters can contain captured voices now
  reflectMatch();
  if(chosen) voicesChanged();                          // a voice captured or deleted: the table's columns
  renderStrip();
  if(!chosen) settingsFilled('sxVoice','elVoice');
}

// "Default" is the voice used last, else the one .env names, else the account's first
// (aron/voice_pick.py): the server says which, and a .env voice the account does not have.
let envMissingSaid='';
function nameDefault(o,d){
  if(!o||o.value) return;
  const def=d.default;
  o.textContent=def?'Default · '+def.name:'Default';
  o.dataset.name=def?def.name:'';
  o.title=def?'Default speaks with '+def.name+', the voice '+def.why+'.':'';
  if(d.env_missing && envMissingSaid!==d.env_missing){
    envMissingSaid=d.env_missing;
    log('warn','the voice .env names (CT_EL_VOICE='+d.env_missing+') is not on this ElevenLabs account'
        +(def?': Default speaks with '+def.name:''));
  }
}

// ---- WAV encoder ----------------------------------------------------------
function encodeWAV(samples,sampleRate){
  const buf=new ArrayBuffer(44+samples.length*2), view=new DataView(buf);
  const ws=(o,s)=>{ for(let i=0;i<s.length;i++) view.setUint8(o+i,s.charCodeAt(i)); };
  ws(0,'RIFF'); view.setUint32(4,36+samples.length*2,true); ws(8,'WAVE');
  ws(12,'fmt '); view.setUint32(16,16,true); view.setUint16(20,1,true);
  view.setUint16(22,1,true); view.setUint32(24,sampleRate,true);
  view.setUint32(28,sampleRate*2,true); view.setUint16(32,2,true); view.setUint16(34,16,true);
  ws(36,'data'); view.setUint32(40,samples.length*2,true);
  let o=44;
  for(let i=0;i<samples.length;i++,o+=2){
    const s=Math.max(-1,Math.min(1,samples[i]));
    view.setInt16(o, s<0?s*0x8000:s*0x7FFF, true);
  }
  return new Blob([view],{type:'audio/wav'});
}
