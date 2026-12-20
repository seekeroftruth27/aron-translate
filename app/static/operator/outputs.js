// Where the captions go besides this page: the wall (the projectors), the website, YouTube and
// ProPresenter. The server sends to them; this page sets the wall's pace and the switches.
import {$, ppStream} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {pushSettings, renderStrip, saveSettings} from './settings.js';
import {ytStartGuess} from './listen.js';
import {several} from './languages.js';
import {engHere} from './transcript.js';

// ---- clearing the wall -----------------------------------------------------
// The server clears what it shows everywhere: the projectors, the website, ProPresenter and
// YouTube (aron/transcript.py). The caption in flight stays off the wall too.
export function clearOutputs(wallOnly){
  chan.cmd('transcript.clear',wallOnly?{wall:true}:{}).catch(e=>log('warn','clear: '+e.message));
}
export function clearWall(){
  clearOutputs(true);
  log('info','wall cleared (transcript kept)');
}
$('clearWall').addEventListener('click',clearWall);
// ---- captions on the channel (aron/outputs/wall.py) ------------------------------
// The wall's pacing (the Wall knobs in the header): words per second the
// typewriter reveals (0 = the sentence at once) and the per-line hold, plus
// how many lines the wall keeps. The server keeps it, so a projector that opens
// later starts with it rather than its .env default (aron/outputs/wall.py).
export const wallWps=$('wallWps'), wallDwell=$('wallDwell'), wallHighlight=$('wallHighlight'),
             wallLines=$('wallLines'), wallBands=$('wallBands'), wallStrip=$('wallStrip');
export function wallBandsN(){ return engHere?.wall?.bands||1; }
export function wallBandsFollow(){
  $('bandsWrap').classList.toggle('hide', !several());
  renderStrip();
}
for(const el of [wallWps,wallDwell,wallHighlight,wallLines,wallBands,wallStrip]) el.addEventListener('change',()=>{
  if(el===wallDwell) wallDwell.dataset.saved='1';
  if(el===wallHighlight) wallHighlight.dataset.saved='1';
  if(el===wallLines) wallLines.dataset.saved='1';
  saveSettings(); renderLinesSeg(); renderStrip();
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

// ---- the wallpaper ---------------------------------------------------------------
// A picture behind the captions on every projector (aron/wallpaper.py). The server keeps
// the picture; the `wallpaper` setting is its id, so the projectors hear of it with the
// wall's pace and a service record notes it.
let paper='';
export const wallpaperId=()=>paper;
export function takeWallpaper(v){ paper=v||''; renderPaper(); }
function renderPaper(){
  const thumb=$('paperThumb');
  thumb.hidden=!paper; $('paperDel').hidden=!paper;
  if(paper) thumb.src='/wallpaper?v='+paper; else thumb.removeAttribute('src');
  $('paperPick').textContent=paper?'Change…':'Choose…';
  $('paperHelp').textContent=paper?'On every projector.':'None: the captions on black.';
}
async function sendPaper(method, body){
  try{
    const r=await fetch('/wallpaper',{method, body, headers:body?{'Content-Type':body.type||'application/octet-stream'}:{}});
    const d=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(d.error||('HTTP '+r.status));
    takeWallpaper(d.wallpaper); saveSettings();
    log('info', paper?'wallpaper set':'wallpaper removed');
  }catch(e){
    $('paperHelp').textContent='Not saved: '+e.message;
    log('warn','wallpaper: '+e.message);
  }
}
$('paperPick').addEventListener('click',()=>$('paperFile').click());
$('paperFile').addEventListener('change',e=>{
  const f=e.target.files&&e.target.files[0]; e.target.value='';
  if(f) sendPaper('POST', f);
});
$('paperDel').addEventListener('click',()=>sendPaper('DELETE'));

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

if(ppStream) ppStream.addEventListener('change',()=>{
  pushSettings();
  log('info', ppStream.checked?'ProPresenter ON — projecting captions':'ProPresenter OFF');   // off, the server clears its line
});
