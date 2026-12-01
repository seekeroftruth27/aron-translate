// Where the captions go besides this page: the wall (the projectors), the website, YouTube and
// ProPresenter. The server sends to them; this page sets the wall's pace and the switches.
import {$, ppStream, webStream} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {resetLat} from './latency.js';
import {renderLights} from './lights.js';
import {caps} from './caps.js';
import {pushSettings, renderStrip, saveSettings} from './settings.js';
import {ytStartGuess} from './listen.js';
import {castSeq} from './transcript.js';

// ---- clearing the wall -----------------------------------------------------
// The server clears what it shows everywhere: the projectors, the website, ProPresenter and
// YouTube (aron/transcript.py). The caption in flight stays off the wall too.
export function clearOutputs(wallOnly){
  chan.cmd('transcript.clear',{upto:castSeq,...(wallOnly?{wall:true}:{})}).catch(e=>log('warn','clear: '+e.message));
}
export function clearWall(){
  clearOutputs(true);
  resetLat();                                        // what the room reads starts here, so do its numbers
  log('info','wall cleared (transcript kept)');
}
$('clearWall').addEventListener('click',clearWall);
// ---- captions on the channel (aron/outputs/wall.py) ------------------------------
// The wall's pacing (the Wall knobs in the header): words per second the
// typewriter reveals (0 = the sentence at once) and the per-line hold, plus
// how many lines the wall keeps. The server keeps it, so a projector that opens
// later starts with it rather than its .env default (aron/outputs/wall.py).
export const wallWps=$('wallWps'), wallDwell=$('wallDwell'), wallHighlight=$('wallHighlight'),
             wallLines=$('wallLines');
// The text size follows the lines (% of the screen's default): 3 lines is the
// reference, 2 lines a little larger so they fill about the same space.
export function wallFont(){ return wallLines.value==='2' ? 115 : 100; }
export function castPace(){
  chan.cmd('wall.pace',{wps:+wallWps.value||0,dwell:+wallDwell.value||0,highlight:+wallHighlight.value||12,
                        lines:+wallLines.value||3,font:wallFont()}).catch(e=>{ if(e.message!=='no answer') log('warn','wall: '+e.message); });
}
chan.on('welcome',()=>castPace());                 // a server started since keeps it again
for(const el of [wallWps,wallDwell,wallHighlight,wallLines]) el.addEventListener('change',()=>{
  if(el===wallDwell) wallDwell.dataset.saved='1';
  if(el===wallHighlight) wallHighlight.dataset.saved='1';
  if(el===wallLines) wallLines.dataset.saved='1';
  saveSettings(); castPace(); renderLinesSeg(); renderStrip();
  log('info','wall: '+(+wallWps.value?wallWps.value+' words/s':'sentence at once')+', '+(+wallDwell.value?'hold '+wallDwell.value+' ms a line':'no hold')+', '+(+wallHighlight.value>=4?'all':wallHighlight.value)+' bright, '+wallLines.value+' lines, size '+wallFont()+'%');
});
// Lines as two stops over the hidden #wallLines, which everything else still reads.
export function renderLinesSeg(){
  for(const b of $('linesSeg').querySelectorAll('button'))
    b.setAttribute('aria-pressed',b.dataset.v===wallLines.value?'true':'false');
}
export function wireLinesStop(b){ b.addEventListener('click',()=>{
  if(wallLines.value===b.dataset.v) return;
  wallLines.value=b.dataset.v;
  wallLines.dispatchEvent(new Event('change'));
}); }
for(const b of $('linesSeg').querySelectorAll('button')) wireLinesStop(b);
// External web relay (optional): forward a finalized caption to the operator's
// own website so phones anywhere can read it. Fire-and-forget through the local
// server (which holds the token) -- a relay failure only logs and never disturbs
// the in-room captions. Only sent when the server advertises a relay AND the Web
// box is ticked.
export function webPublishing(){ return caps.publish && webStream.checked; }
function ytStatus(){
  fetch('/youtube').then(r=>r.json()).then(d=>{
    const h=$('ytHelp'); if(!h) return;
    h.textContent=(d.live
        ? (d.err?'Live: YouTube refused the last caption ('+d.err+'). ':'Live: posting '+(d.lang||'').toUpperCase()+' captions ('+d.posted+' sent). ')
        : 'Live posting is off (CT_YOUTUBE_CAPTION_URL). ')
      +d.kept+' lines kept for the replay.';
  }).catch(()=>{});
}
function ytDefaultStart(){
  const el=$('ytStart'); if(!el || el.value) return;
  const d=new Date(ytStartGuess||Date.now());
  el.value=[d.getHours(),d.getMinutes(),d.getSeconds()].map(n=>String(n).padStart(2,'0')).join(':');
}
function ytDownload(what){
  const v=($('ytStart').value||'').split(':').map(Number);
  if(v.length<2 || v.some(isNaN)){ log('warn','YouTube '+what+': set when the stream started'); return; }
  const d=new Date(); d.setHours(v[0],v[1],v[2]||0,0);
  if(d.getTime()>Date.now()) d.setDate(d.getDate()-1);   // a time later than now: yesterday's stream
  const url=(what==='.mp3'?'/youtube/voice.mp3':'/youtube/captions.srt')+'?start='+d.getTime();
  if(what!=='.mp3'){ location.href=url; return; }
  fetch(url,{method:'HEAD'}).then(r=>{   // say why instead of opening an error page
    if(r.ok) location.href=url;
    else log('warn','YouTube voice: '+(r.status===409?'nothing voiced since then (Speak off, or Rec cleared)':'HTTP '+r.status));
  }).catch(e=>log('warn','YouTube voice failed: '+e.message));
}
if($('ytDl')){
  $('ytDl').addEventListener('click',()=>ytDownload('.srt'));
  $('ytVoice').addEventListener('click',()=>ytDownload('.mp3'));
  $('ytWrap').addEventListener('focusin',()=>{ ytDefaultStart(); ytStatus(); });
  $('ytWrap').addEventListener('mouseenter',()=>{ ytDefaultStart(); ytStatus(); });
}
if(webStream) webStream.addEventListener('change',()=>{
  localStorage.setItem('ct_webstream', webStream.checked?'1':'0'); pushSettings();
  log('info', webStream.checked?'web captions ON — streaming to your site':'web captions OFF');
  renderLights();
});

// ProPresenter projection, the auditorium-screen twin of the website relay: the
// local server drives ProPresenter's on-screen Message (it holds the LAN address;
// a browser can't reach ProPresenter's API for CORS). Same fire-and-forget shape
// -- a failure only logs, never touching the in-room captions or projector window.
// Only sent when the server advertises ProPresenter AND the box is ticked. The
// Message carries each finalized caption's text -- or, with follow-the-Mic, none:
// it is just shown and cleared with the Mic (see ppFollowMic).
export function projecting(){ return caps.propresenter && ppStream.checked; }
if(ppStream) ppStream.addEventListener('change',()=>{
  localStorage.setItem('ct_ppstream', ppStream.checked?'1':'0'); pushSettings();
  log('info', ppStream.checked?'ProPresenter ON — projecting captions':'ProPresenter OFF');   // off, the server clears its line
});
