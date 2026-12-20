// The engine owns the session. Only browser observations and a recovery copy live here.
import {$, deviceSel, gainEl, transcript, ttsOutSel} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {engSnap, engSnapEpoch, engView, fillCells, KEEP_ROWS, langBadge, laneCells, placeRow, srcRows} from './transcript.js';

export const J={started:null, rows:[], events:[], log:[], dirty:false,
                long:{n:0,total_ms:0,max_ms:0}};       // this page's main-thread stalls over 200 ms
try{
  new PerformanceObserver(l=>{ for(const e of l.getEntries()) if(J.started && e.duration>200){
    J.dirty=true; J.long.n++; J.long.total_ms+=Math.round(e.duration); J.long.max_ms=Math.max(J.long.max_ms,Math.round(e.duration)); } })
    .observe({type:'longtask'});
}catch(e){}                                     // a browser without it: none counted
export function jEvent(kind,data){ J.events.push({at:Date.now(),kind,...data}); J.dirty=true; }
export function optText(sel){ const o=sel&&sel.selectedOptions&&sel.selectedOptions[0]; return o?o.textContent.trim():''; }
let owner=false, sending=null, lastDevices='', epoch=null;
export function needsRecovery(){ return owner && J.id && epoch && (!chan.live || epoch!==chan.epoch); }
// Reconnect after a server restart. A saved service normally lacks at most a few seconds.
// With disk saving off the page can still return the rows it saw, in bounded messages.
export async function recoverSession(){
  if(!chan.live || engSnapEpoch!==chan.epoch) throw new Error('waiting for the server snapshot');
  const previous=engSnap?.recovery, id=J.id;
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
    if(J.id){ J.rows=[]; J.log=[]; J.events=[]; transcript.textContent=''; srcRows.clear(); }
    J.id=s.session; J.started=s.started||Date.now(); lastDevices='';
  }
  owner=s.client===chan.client; epoch=chan.epoch;
}
async function sendObservations(flush){
  if(!J.id || !owner) return true;
  if(needsRecovery()) return false;
  if(!chan.live) return false;
  const devices={'Input device':optText(deviceSel)||'Default device','Gain':gainEl.value+' dB',
                 'Voice output':optText(ttsOutSel)||'This window'};
  const key=JSON.stringify(devices);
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
// ---- resuming the service on a reopened page ----------------------------------
// A page reopened mid-service (closed by accident, a crash, another browser)
// picks up the last session: its transcript rows come back and it goes on
// writing the same session record instead of starting a second one. The server
// only offers a session a page has LEFT (aron/record.py marks it as the page's
// channel goes), within 20 minutes (server.py /session/resume). Restored rows are
// the record's text -- no replay clips, not
// editable. Start fresh empties the columns and starts a new record on the next
// Start; the room's screens are left alone (Clear wall is for those).
export async function resumeService(){
  if(J.started) return;
  let rec; try{ rec=await (await fetch('/session/resume',{cache:'no-store'})).json(); }catch(e){ return; }
  if(J.started || !rec || !rec.id || !Array.isArray(rec.rows) || !rec.rows.length) return;  // Start won the race
  J.id=rec.id; J.started=rec.started||Date.now(); J.rows=rec.rows;
  const visible=J.rows.slice(rec.cleared_rows||0);
  const shown=visible.filter(r=>r && (r.src || r.tgt)).length;
  for(const r of visible.slice(-KEEP_ROWS)) restoreRow(r);     // the panel's share; the record keeps them all
  if(engSnap && engSnap.state && engSnap.state.session===J.id) engView(engSnap);   // the server still has it
  const since=new Date(J.started).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
  showResumeNote(since, shown);
  log('ok','resumed the service from '+since+' ('+shown+' caption'+(shown===1?'':'s')+'); press Start to carry on');
}
function restoreRow(r){
  if(!r || (!r.src && !r.tgt)) return;
  const el=document.createElement('div'), cells=laneCells(r);
  el.className='line src'; el.textContent=r.src||'';
  const lb=langBadge(r.src_lang); if(lb) el.appendChild(lb);
  fillCells(cells, r);                                      // its captions, each in its language's cell
  placeRow(el, cells, true);                                // newest at the top, as live rows are
}
function showResumeNote(since, n){
  const note=document.createElement('div'); note.className='resume-note'; note.setAttribute('role','status');
  note.innerHTML='<span>Resumed the service from <b></b> &middot; <span class="n"></span>. Press Start to carry on.</span>'
    +'<button type="button" class="btn sm fresh" title="Empty the columns and start a new session record">Start fresh</button>'
    +'<button type="button" class="btn ico sm" aria-label="Dismiss">&times;</button>';
  note.querySelector('b').textContent=since;
  note.querySelector('.n').textContent=n+' caption'+(n===1?'':'s');
  note.querySelector('.fresh').addEventListener('click',()=>{ startFresh(); note.remove(); });
  note.querySelector('[aria-label="Dismiss"]').addEventListener('click',()=>note.remove());
  transcript.parentNode.insertBefore(note, transcript);
}
function startFresh(){
  const id=J.id;
  owner=false; epoch=null;
  if(id) chan.cmd('session.new',{id}).catch(e=>log('warn','start fresh: '+e.message));   // not offered again
  transcript.textContent=''; srcRows.clear();
  Object.assign(J,{started:null,id:undefined,rows:[],events:[],dirty:false});
  log('info','started fresh: a new session record begins on Start');
}
export async function downloadTranscriptHtml(){
  if(!J.started){ log('warn','nothing to export yet'); return; }
  if(!await jPush()){ log('warn','export failed: the local server did not take the session record'); return; }
  const a=document.createElement('a');
  a.href='/session/download?id='+encodeURIComponent(J.id); a.download=J.id+'.html';
  document.body.appendChild(a); a.click(); a.remove();
  log('ok','exported the session ('+J.rows.length+' rows) to HTML');
}

$('dlHtml').addEventListener('click',downloadTranscriptHtml);
// Download: one glyph in the ribbon, a menu of the two files.
const dlBtn=$('dlBtn'), dlMenu=$('dlMenu');
function setDlOpen(open){ dlMenu.hidden=!open; dlBtn.setAttribute('aria-expanded',open?'true':'false'); }
dlBtn.addEventListener('click',e=>{ e.stopPropagation(); setDlOpen(dlMenu.hidden); });
dlMenu.addEventListener('click',()=>setDlOpen(false));
document.addEventListener('click',e=>{ if(!dlMenu.hidden && !dlMenu.contains(e.target)) setDlOpen(false); });
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !dlMenu.hidden) setDlOpen(false); });
