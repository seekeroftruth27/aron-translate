// The session's audio recording (app/recorder.py): the switch, Autosave and the download.
import {$, keyHint} from './dom.js';
import {log} from './diag.js';
import {caps} from './caps.js';
import {saveSettings} from './settings.js';

// ---- the session recording -------------------------------------------------
// Every clip the TTS stage produces is already kept by the local server (see
// app/recorder.py) together with the sentence it speaks and when it was spoken.
// This tab holds NONE of that audio -- it only shows what the buffer has and
// asks for it to be saved -- which is why a reload, a crashed tab or a second
// window costs the recording nothing.
export const recBox=$('rec'), recAutoBox=$('recAuto'), recStat=$('recStat'),
             recSaveBtn=$('recSave'), recClearBtn=$('recClear'), dlAudioBtn=$('dlAudio');
export let recState={clips:0,seconds:0,bytes:0,enabled:false,autosave:false};
function hms(sec){
  sec=Math.max(0,Math.round(sec));
  const h=Math.floor(sec/3600), m=Math.floor(sec/60)%60, s=sec%60;
  return (h?h+':'+String(m).padStart(2,'0'):m)+':'+String(s).padStart(2,'0');
}
export function renderRec(st){
  recState=st||recState;
  const on=!!recState.enabled, n=recState.clips||0;
  recBox.checked=on; recAutoBox.checked=!!recState.autosave;
  // The readout is the recording's own two facts: how much audio, and how many
  // lines of it. "full" is the only state that needs explaining, because it is
  // the only one where speaking on is no longer being recorded.
  recStat.textContent = recState.full ? '⚠ buffer full — save and discard to keep recording'
    : n ? (hms(recState.seconds)+' · '+n+' line'+(n===1?'':'s')
           +(recState.saved_current?' · saved':''))
    : (on?'nothing recorded yet':'off');
  // In the Download menu: there whenever the server records, usable once it has.
  dlAudioBtn.classList.toggle('hide', !caps.record);
  dlAudioBtn.disabled=!n;
  dlAudioBtn.title = n ? 'The spoken translation: mp3, subtitles and transcript in one .zip'+keyHint('A')+'.'
    : on ? 'Nothing recorded yet.' : 'Turn on Record speech in Settings first.';
  recSaveBtn.disabled=recClearBtn.disabled=!n;
}
export async function recCall(action,extra){
  try{
    const r=await fetch('/record',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action,...(extra||{})})});
    const d=await r.json();
    if(d.error){ log('warn','recording: '+d.error); return null; }
    renderRec(d); return d;
  }catch(e){ log('warn','recording: '+e.message); return null; }
}
recBox.addEventListener('change',()=>{ recCall(recBox.checked?'on':'off'); saveSettings(); });
recAutoBox.addEventListener('change',()=>{
  recCall(recAutoBox.checked?'autosave_on':'autosave_off'); saveSettings();
});
recSaveBtn.addEventListener('click',async()=>{
  recSaveBtn.disabled=true;
  const d=await recCall('save',{reason:'operator'});
  if(d&&d.saved) log('ok','recording saved to '+d.saved);
  recSaveBtn.disabled=false;
});
recClearBtn.addEventListener('click',async()=>{
  // Deliberately unguarded by anything but this warning: it is one service's
  // audio, and the operator pressing it between services is the normal case.
  if(recState.clips && !confirm('Discard '+hms(recState.seconds)+' of recorded speech?')) return;
  await recCall('clear'); log('info','recording buffer cleared');
});
// Straight to the browser's downloader rather than through fetch(): a service is
// tens of megabytes, and this way the bytes stream to disk instead of through a
// Blob in this tab. Content-Disposition names the file.
export function downloadRecording(fmt){
  if(!caps.record || !recState.clips){ log('warn','nothing recorded yet'); return; }
  const a=document.createElement('a');
  a.href='/record/download?fmt='+(fmt||'zip');
  document.body.appendChild(a); a.click(); a.remove();
  log('ok','saving '+hms(recState.seconds)+' of recorded speech…');
}
dlAudioBtn.addEventListener('click',()=>downloadRecording('zip'));
// Auto-save on exit. The audio never left the server, so the whole request is a
// couple of dozen bytes -- small enough for sendBeacon, which is the only thing
// a closing window is guaranteed to finish. The server ALSO saves on its own way
// down (atexit), so a window closed with the browser still running and a server
// stopped without the window are both covered.
addEventListener('pagehide',()=>{
  if(!caps.record || !recAutoBox.checked || !recState.clips) return;
  try{
    navigator.sendBeacon('/record', new Blob(
      [JSON.stringify({action:'save',reason:'window closed'})],{type:'application/json'}));
  }catch(e){}
});
