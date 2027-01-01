// This page's share of the session record (aron/record.py). The engine owns the session and writes
// its rows. The page sends what only it saw: its devices, its log, how the voice played. It also
// keeps a copy of the rows, for a server that restarts and has lost them.
import {chan} from './chan.js';

// What the page lends it: its devices by name, and what to do as another session takes this one's place.
export const page={devices:()=>({}), anew(){}};

export const J={started:null, rows:[], events:[], log:[], dirty:false,
                long:{n:0,total_ms:0,max_ms:0}};       // this page's main-thread stalls over 200 ms
try{
  new PerformanceObserver(l=>{ for(const e of l.getEntries()) if(J.started && e.duration>200){
    J.dirty=true; J.long.n++; J.long.total_ms+=Math.round(e.duration); J.long.max_ms=Math.max(J.long.max_ms,Math.round(e.duration)); } })
    .observe({type:'longtask'});
}catch(e){}                                     // a browser without it: none counted
export function jEvent(kind,data){ J.events.push({at:Date.now(),kind,...data}); J.dirty=true; }
// The record's copy of a row the server wrote: not sent back, unless the server has lost it.
export function keepRow(j){
  if(!j || !j.n) return;
  while(J.rows.length<j.n-1) J.rows.push({});
  J.rows[j.n-1]=j;
}

// ---- the event log: the newest LOG_MAX lines for the page to show, and all of them for the record
export const LOG=[];
const LOG_MAX=300, J_LOG_MAX=10000, readers=[];
export function onLog(fn){ readers.push(fn); }
export function log(level,msg,local=true){
  const e={t:new Date().toLocaleTimeString(),level:level||'info',msg};
  LOG.push(e); if(LOG.length>LOG_MAX) LOG.shift();
  if(local){                                    // false: the server's own line, which it has kept
    J.log.push({at:Date.now(),level:e.level,msg}); if(J.log.length>J_LOG_MAX) J.log.shift();
    J.dirty=true;
  }
  for(const fn of readers) fn(e);
}

// ---- the session
let snap=null, snapEpoch=null;                  // the server's transcript, as this connection was told
chan.on('snapshot:transcript',d=>{ snap=d; snapEpoch=chan.epoch; });
let owner=false, sending=null, lastDevices='', epoch=null;
export function needsRecovery(){ return owner && J.id && epoch && (!chan.live || epoch!==chan.epoch); }
// Reconnect after a server restart. A saved service normally lacks at most a few seconds.
// With disk saving off the page can still return the rows it saw, in bounded messages.
export async function recoverSession(){
  if(!chan.live || snapEpoch!==chan.epoch) throw new Error('waiting for the server snapshot');
  const previous=snap?.recovery, id=J.id;
  if(previous?.id && previous.id!==id){ epoch=chan.epoch; return; }
  // Include the tail so a late translation or an edit of an existing row also survives.
  const run=chan.epoch;
  let offset=Math.max(0,(previous?.rows||0)-100);
  do{
    const rows=[];
    let size=0;
    for(const row of J.rows.slice(offset,offset+100)){
      size+=JSON.stringify(row).length;
      if(rows.length && size>40000) break;
      rows.push(row);
    }
    try{
      if(size>60000 && rows.length===1 && JSON.stringify(rows[0]).length>60000) throw new Error('oversized row');
      await chan.cmd('record.recover',{id,offset,started:J.started,rows});
    }catch(e){
      if(e.message==='no answer') throw e;
      log('warn','Could not restore the last rows. Continuing with the server copy. '+e.message);
      break;
    }
    if(run!==chan.epoch) throw new Error('server restarted during recovery');
    offset+=rows.length;
  }while(offset<J.rows.length && J.id===id);
  epoch=run;
}
export function adoptSession(s){
  if(J.id!==s.session){
    if(J.id){ J.rows=[]; J.log=[]; J.events=[]; page.anew(); }
    J.id=s.session; J.started=s.started||Date.now(); lastDevices='';
  }
  owner=s.client===chan.client; epoch=chan.epoch;
}
// Start fresh: this session is over, and its rows are not offered again.
export function forgetSession(){
  const id=J.id;
  owner=false; epoch=null;
  if(id) chan.cmd('session.new',{id}).catch(e=>log('warn','start fresh: '+e.message));
  Object.assign(J,{started:null,id:undefined,rows:[],events:[],dirty:false});
}
async function sendObservations(flush){
  if(!J.id || !owner) return true;
  if(needsRecovery()) return false;
  if(!chan.live) return false;
  const devices=page.devices(), key=JSON.stringify(devices);
  if(!flush && !J.dirty && key===lastDevices) return true;
  const id=J.id;
  do{
    const events=J.events.splice(0,25), lines=J.log.splice(0,25);
    try{
      await chan.cmd('record.browser',{id,events,log:lines,devices,flush,
        page:{ua:navigator.userAgent,url:location.href},long_tasks:J.long});
      lastDevices=key;
    }catch{
      if(J.id===id){ J.events.unshift(...events); J.log.unshift(...lines); }
      return false;
    }
  }while(flush && J.id===id && (J.events.length||J.log.length));
  J.dirty=!!(J.events.length||J.log.length);
  return true;
}
export async function jPush(flush=true){
  if(sending){ await sending; if(!flush) return true; }
  try{ sending=sendObservations(flush); return await sending; }finally{ sending=null; }
}
setInterval(()=>{ if(owner && !sending && chan.live) jPush(false); },1000);
document.addEventListener('visibilitychange',()=>{
  if(document.visibilityState==='hidden' && J.dirty) jPush(false);
});
// The record as a page to keep (session.html), through the browser's own download.
export async function downloadSession(){
  if(!J.started){ log('warn','nothing to export yet'); return; }
  if(!await jPush()){ log('warn','export failed: the local server did not take the session record'); return; }
  const a=document.createElement('a');
  a.href='/session/download?id='+encodeURIComponent(J.id); a.download=J.id+'.html';
  document.body.appendChild(a); a.click(); a.remove();
  log('ok','exported the session ('+J.rows.length+' rows) to HTML');
}
