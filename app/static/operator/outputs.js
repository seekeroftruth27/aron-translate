// Where the captions go besides this page: the wall (the projectors), the website, YouTube and
// ProPresenter. The server sends to them; this page sets the wall's pace, and places.js which
// language goes where.
import {$} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {renderStrip, saveSettings} from './settings.js';
import {ytStartGuess} from './listen.js';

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
// typewriter reveals (0 = the sentence at once), and how many lines the wall
// keeps. The server keeps it, so a projector that opens later starts with it
// rather than its .env default (aron/outputs/wall.py).
export const wallWps=$('wallWps'), wallHighlight=$('wallHighlight'), wallLines=$('wallLines'), wallOwnLine=$('wallOwnLine');
// Typing is a slider over these rates, in words a second: each one as far as the eye tells them apart, a few faster
// ones, and at its end the whole sentence at once (0 to the server). One saved that is not here shows at the nearest.
export const RATES=[2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,24,30,40,0];
export const wallRate=()=>String(RATES[+wallWps.value]);
export function setWallRate(v){
  if(v==null) return;
  const last=RATES.length-1;
  let at=last; if(+v) for(let i=at=0;i<last;i++) if(Math.abs(RATES[i]-v)<Math.abs(RATES[at]-v)) at=i;
  wallWps.value=String(at);
}
export const wallRateText=()=>+wallRate() ? wallRate()+' words/s' : 'sentence at once';
export function renderWallRate(){ $('wallWpsV').textContent=wallRateText(); wallWps.setAttribute('aria-valuetext',wallRateText()); }
wallWps.addEventListener('input',()=>{ renderWallRate(); saveSettings(); renderStrip(); });
for(const el of [wallHighlight,wallLines]) el.addEventListener('change',()=>{
  if(el===wallHighlight) wallHighlight.dataset.saved='1';
  if(el===wallLines) wallLines.dataset.saved='1';
  saveSettings(); renderLinesSeg(); renderStrip();
});
wallOwnLine.addEventListener('change',()=>{ saveSettings(); });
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

function ytStatus(){
  fetch('/youtube').then(r=>r.json()).then(d=>{
    const h=$('ytHelp'); if(!h) return;
    h.textContent=(!d.live ? '' : d.err ? 'YouTube refused the last caption ('+d.err+')\n' : 'Live, '+d.posted+' lines sent\n')
      +'Enter when the stream started ('+d.kept+' lines so far)';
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
