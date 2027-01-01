// The top line: what is wrong anywhere (shared/health.js), the link to the server, and what the
// service has cost. And what the Download menu has to give.
import {$} from './dom.js';
import {caps, onSettings} from './settings.js';
import {chan} from '../shared/chan.js';
import {listening} from '../shared/capture.js';
import {clearLocal, localIssue, takeHealth, takeInstances} from '../shared/health.js';
import {log} from '../shared/record.js';

let engine=null, was=false;
export let screens=0, recording={clips:0};
const PARTS={
  health:takeHealth, instances:takeInstances,
  engine(v){ engine=v; link(); },
  cost:v=>cost(v.cost),
  outputs(v){ screens=v.projectors||0; showScreens(); },
  record(v){ recording=v; showRecording(); },
};
for(const k of Object.keys(PARTS)) chan.on('status.'+k,PARTS[k]);
chan.on('snapshot:status',d=>{ for(const k of Object.keys(PARTS)) if(k in d) PARTS[k](d[k]); });
chan.on('log',d=>log(d.level,d.msg,false));
chan.on('state',s=>{
  if(s==='live'){ if(was) log('info','server link back'); was=true; }
  else if(s==='reconnecting' && was) log('warn','server link lost: reconnecting');
  link();
});
function link(){
  if(chan.state==='reconnecting' && was) localIssue('link','error','Lost the link to Áron on this computer',
    'Its window may have been closed. If it does not come back in a few seconds, start Áron again.');
  else if(chan.live && engine && engine.stuck>0) localIssue('link','error','Áron is not answering',
    'It is busy or stuck. If it does not recover in a few seconds, close its window and start it again.');
  else clearLocal('link');
}
// This page is older than the server: loaded again, once, and never in the middle of a service.
chan.on('refused',()=>{
  if(!listening && sessionStorage.getItem('ct_reloaded')!=='1'){ sessionStorage.setItem('ct_reloaded','1'); location.reload(); }
  else log('warn','this page is older than the server: reload it when you can');
});
chan.on('welcome',()=>sessionStorage.removeItem('ct_reloaded'));

function cost(c){
  if(!c) return;
  const usd=v=>'$'+(v<10?v.toFixed(2):v.toFixed(1)), box=$('costBox');
  box.textContent=c.total>=0.005?'≈ '+usd(c.total):'';
  box.title=['What this has cost since Áron was started, about',
    ...Object.entries(c.lines).sort((a,b)=>b[1]-a[1]).map(([k,v])=>k+'  '+usd(v))].join('\n');
}
function showScreens(){
  $('screenBtn').classList.toggle('on',screens>0);
  $('screenState').textContent=screens>1?screens+' showing':screens?'Showing':'Open it';
}
function minutes(s){ const m=Math.round(s/60); return m<1?'less than a minute':m<60?m+' min':Math.floor(m/60)+' h '+m%60+' min'; }
function showRecording(){
  const n=recording.clips||0;
  $('dlAudio').hidden=!(caps.record && caps.tts); $('dlAudio').disabled=!n;
  $('dlAudioSay').textContent=n?minutes(recording.seconds||0)+' of audio with subtitles, .zip':'Nothing spoken yet';
  if(recording.dir) $('keptAt').textContent='Every service is also saved in '+recording.dir+'.';
}
showScreens(); onSettings(showRecording);
