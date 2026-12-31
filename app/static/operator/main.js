// The operator page starts here (index.html). Every module is imported below, in the order the
// page's one script had them, and each adds its own handlers as it loads. Then come the
// buttons that open other pages, the keys, and what runs once every module is in.
//
// window.aron holds each module's exports by module, for the bench and the browser's console:
// aron.listen.listening, aron.mic.operatorMode('singing','key').
import * as dom from './dom.js';
import * as chan from './chan.js';
import * as voice from './voice.js';
import * as status from './status.js';
import * as transcript from './transcript.js';
import * as diag from './diag.js';
import * as latency from './latency.js';
import * as record from './record.js';
import * as recording from './recording.js';
import * as layout from './layout.js';
import * as languages from './languages.js';
import * as mic from './mic.js';
import * as lights from './lights.js';
import * as attendant from './attendant.js';
import * as caps from './caps.js';
import * as settings from './settings.js';
import * as listen from './listen.js';
import * as sensors from './sensors.js';
import * as speaker from './speaker.js';
import * as player from './player.js';
import * as outputs from './outputs.js';
import * as health from './health.js';

window.aron={dom, chan, voice, status, transcript, diag, latency, record, recording, layout, languages, mic,
             lights, attendant, caps, settings, listen, sensors, speaker, player, outputs, health};

// The caption strip is its own page, served at /projector (app/projector.html). The Project
// button opens it in a new window: drag it to the big screen and fullscreen it (F11). The same
// page can be pointed at from a ProPresenter web object, or opened on another computer (CT_LAN=1).
dom.$('project').addEventListener('click',()=>window.open('/projector','aronProjector','width=1280,height=400'));
dom.$('helpBtn').addEventListener('click',()=>window.open('/help','_blank','noopener'));

// The page's keys: Space, H, A, W, and the Mic's 1, 2 and 3. They work only while Settings ›
// Listen › Keyboard shortcuts is on, and it is off unless the operator turns it on: this page shares a
// keyboard with whatever else runs the service, and a key meant for that stopped the listening,
// cleared the wall or took the Mic by hand here (2026-12-20: a KVM switch's hotkey, Scroll Lock,
// Scroll Lock, 2, muted the Mic and took it off Auto at every switch).
// With them on, a 1, 2 or 3 within KVM_MS of a key such as those pressed alone is still the
// switch's and not the operator's, who reaches for the Mic with the number alone.
const KVM_LEAD=new Set(['ScrollLock','Control','Shift','Alt','AltGraph','Meta','OS','CapsLock','NumLock','Pause']);
const KVM_MS=2000;
let leadAt=-Infinity;
document.addEventListener('keydown',e=>{
  if(!dom.keysBox.checked) return;
  if(KVM_LEAD.has(e.key)){ leadAt=performance.now(); return; }
  if(['INPUT','SELECT','BUTTON','TEXTAREA'].includes(e.target.tagName)||e.metaKey||e.ctrlKey||e.altKey||e.repeat) return;
  if((e.key==='1'||e.key==='2'||e.key==='3') && performance.now()-leadAt<KVM_MS){
    diag.log('info','Mic key '+e.key+' ignored: it came just after a key a KVM switch uses');
    return;
  }
  if(e.code==='Space'){ e.preventDefault(); listen.userStart(); }
  else if(e.key==='h'||e.key==='H'){ record.downloadTranscriptHtml(); }
  else if(e.key==='a'||e.key==='A'){ recording.downloadRecording('zip'); }
  else if(e.key==='w'||e.key==='W'){ outputs.clearWall(); }
  // The Mic on 1/2, and 3 hands it back to the Gates (Auto). Digits rather than
  // initials because the operator is reaching for these mid-service without looking.
  else if(e.key==='1'){ mic.operatorMode('speaking','key'); }
  else if(e.key==='2'){ mic.operatorMode('singing','key'); }
  else if(e.key==='3'){ mic.micToAuto(); }
});

// ---- init -----------------------------------------------------------------
// The server's settings come with the channel's snapshot (applySettings).
try { layout.loadTheme(); } catch(e) { console.warn('loadTheme', e); }
try { settings.loadSettings(); } catch(e) { console.warn('loadSettings', e); }
try { attendant.renderAttendant(); attendant.sendAttendant(); } catch(e) { console.warn('attendant', e); }
// After loadSettings, so the badge shows the restored autoMode. The MODE itself
// is always SPEAKING on load -- deliberately not persisted (see setServiceMode).
mic.renderModeUI();
try { settings.renderKeys(); } catch(e) { console.warn('renderKeys', e); }
try { listen.refreshDevices(); } catch(e) { console.warn('refreshDevices', e); }
try { caps.loadCaps().finally(()=>{ layout.fitAll(true); settings.settingsSettled(); }).finally(()=>transcript.engRejoin(transcript.engHere))
        .finally(()=>speaker.vpStart()); }
catch(e) { console.warn('loadCaps', e); }
// A first fit now, and again once the fonts are in (they change every width).
layout.fitToWindow();
document.fonts?.ready.then(()=>layout.fitAll(true));
// Warm the detector at load rather than on Start: it is 16 MB off disk and about
// a second to compile, and paying that while the operator is pressing Start would
// blind the first seconds of a service.
try { sensors.mdLoad(); } catch(e) { console.warn('mdLoad', e); }
// Pick up a service a page left in the last 20 minutes (see resumeService).
try { record.resumeService(); } catch(e) { console.warn('resumeService', e); }
// ?autostart=1 (a scheduled task opening the page before a service): Web on, then Start.
try { autostartFromUrl(); } catch(e) { console.warn('autostart', e); }

// Opened as /?autostart=1 -- by Windows Task Scheduler before a service (see
// docs/scheduled-start.md) -- the page turns Web captions on when a relay is
// configured and starts listening by itself, as if the operator had pressed
// Start. The microphone must already be allowed for this page in the browser
// (it is, once the operator has started from it before). The parameter is then
// taken off the address, so reloading the page doesn't start it again.
async function autostartFromUrl(){
  const q=new URLSearchParams(location.search);
  if(q.get('autostart')!=='1') return;
  history.replaceState(null,'',location.pathname);
  // Wait for loadCaps (its languages fill in when /caps answers), up to 20 s.
  for(let i=0;i<100 && !Object.keys(caps.caps.languages||{}).length;i++) await new Promise(r=>setTimeout(r,200));
  if(caps.caps.publish && dom.webStream && !dom.webStream.checked){
    dom.webStream.checked=true; dom.webStream.dispatchEvent(new Event('change'));
  }
  if(listen.listening) return;
  diag.log('info','auto-start: starting to listen (scheduled)');
  await listen.start();
}
