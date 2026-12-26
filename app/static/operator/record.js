// The session on the operator page: its devices, the last service taken up again on a page
// reopened, Start fresh, and Download. What the page keeps and sends is shared/record.js.
import {$, deviceSel, gainEl, transcript} from './dom.js';
import {usual} from './devices.js';
import {downloadSession, forgetSession, J, log, page} from '../shared/record.js';
import {draw, empty} from './rows.js';
import {engSnap, engView} from './transcript.js';

export * from '../shared/record.js';
export function optText(sel){ const o=sel&&sel.selectedOptions&&sel.selectedOptions[0]; return o?o.textContent.trim():''; }
page.devices=()=>({'Input device':optText(deviceSel)||'Default device','Gain':gainEl.value+' dB',
                   'Default output':usual||'not known'});
page.anew=()=>empty();
// ---- resuming the service on a reopened page ----------------------------------
// A page reopened mid-service (closed by accident, a crash, another browser)
// picks up the last session: its transcript rows come back and it goes on
// writing the same session record instead of starting a second one. The server
// only offers a session a page has LEFT (aron/record.py marks it as the page's
// channel goes), within 20 minutes (server.py /session/resume). Restored rows are
// the record's text: not editable, and Replay makes their speech anew. Start fresh empties the columns and starts a new record on the next
// Start; the room's screens are left alone (Clear wall is for those).
export async function resumeService(){
  if(J.started) return;
  let rec; try{ rec=await (await fetch('/session/resume',{cache:'no-store'})).json(); }catch(e){ return; }
  if(J.started || !rec || !rec.id || !Array.isArray(rec.rows) || !rec.rows.length) return;  // Start won the race
  J.id=rec.id; J.started=rec.started||Date.now(); J.rows=rec.rows;
  const visible=J.rows.slice(rec.cleared_rows||0);
  const shown=visible.filter(r=>r && (r.src || r.tgt)).length;
  empty((rec.cleared_rows||0)+1); draw();
  if(engSnap && engSnap.state && engSnap.state.session===J.id) engView(engSnap);   // the server still has it
  const since=new Date(J.started).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
  showResumeNote(since, shown);
  log('ok','resumed the service from '+since+' ('+shown+' caption'+(shown===1?'':'s')+'); press Start to carry on');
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
  forgetSession();
  page.anew();
  log('info','started fresh: a new session record begins on Start');
}

$('dlHtml').addEventListener('click',downloadSession);
// Download: one glyph in the ribbon, a menu of the two files.
const dlBtn=$('dlBtn'), dlMenu=$('dlMenu');
function setDlOpen(open){ dlMenu.hidden=!open; dlBtn.setAttribute('aria-expanded',open?'true':'false'); }
dlBtn.addEventListener('click',e=>{ e.stopPropagation(); setDlOpen(dlMenu.hidden); });
dlMenu.addEventListener('click',()=>setDlOpen(false));
document.addEventListener('click',e=>{ if(!dlMenu.hidden && !dlMenu.contains(e.target)) setDlOpen(false); });
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !dlMenu.hidden) setDlOpen(false); });
