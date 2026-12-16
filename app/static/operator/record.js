// The session record: this page's copy, the server's (aron/record.py) that it keeps in step,
// picking a service up again on a reopened page, and the downloads.
import {$, deviceSel, elVoice, musicGateSel, exprTags, gainEl, modelSel, ppStream, speedEl, steadyBox, sxVoice,
        transcript, ttsBox, ttsOutSel, ttsProv} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {LAT, REASONS, RT} from './latency.js';
import {routerOn, sonioxWrites} from './lights.js';
import {caps, LANG_NAMES} from './caps.js';
import {autoFlip, homeLang, langs, several} from './languages.js';
import {autoMode, autoPrayer} from './mic.js';
import {earLabels, earsEnabled, earWaitMs, hearOn, selectedEars} from './settings.js';
import {paceName, sonioxTranslateWanted, sxModel} from './listen.js';
import {engSnap, engView, fillCells, KEEP_ROWS, langBadge, laneCells, placeRow, srcRows} from './transcript.js';
import {laneOut} from './lanes.js';
import {recAutoBox, recBox} from './recording.js';
import {wallBands, wallDwell, wallFont, wallHighlight, wallLines, wallWps} from './outputs.js';
import {elModelId, sxModelId, ttsProvider, voiceFitMode} from './voice.js';
import {matchOn} from './speaker.js';
// Settings › Voice › When behind, as the record names it (what the voice did, after the keys had their say).
const FIT_NAMES={condense:'say it shorter, then leave out what matters least', luna:'leave out what matters least (Luna)',
                 late:'leave out what is 30 s late'};
import {voiceDelayS} from './player.js';

// The session record (see "the session record" below): declared up here because
// log() feeds it from the first line the page writes.
export const J={opened:Date.now(), started:null, rows:[], events:[], log:[], logN:0, cfg0:null, cfg:null, dirty:false,
                long:{n:0,total_ms:0,max_ms:0}};       // this page's main-thread stalls over 200 ms
try{
  new PerformanceObserver(l=>{ for(const e of l.getEntries()) if(J.started && e.duration>200){
    J.long.n++; J.long.total_ms+=Math.round(e.duration); J.long.max_ms=Math.max(J.long.max_ms,Math.round(e.duration)); } })
    .observe({type:'longtask'});
}catch(e){}                                     // a browser without it: none counted
// ---- the session record -----------------------------------------------------
// What a review after the service needs and the caption grid does not hold: for
// each row, when it was heard, what every extra ear heard, the Router's scores,
// who translated it (Soniox or which model, and why), the translator's delivery
// tag, timings and any hand edit; the settings when listening first started and
// every change after, with its time; listening on/off, service mode, Clear; and
// the event log. Rows stay in the record when the grid is cleared.
//
// The page pushes the record to the local server (POST /session) every few
// seconds while it changes. The server keeps it on disk as
// recordings/<session>/session.json + session.html (so a crash or a closed
// window loses at most the last push), puts the same two files into a speech
// recording's save and .zip, and serves them to the ⭳ HTML button. The HTML is
// app/session.html with the record inside it: one renderer for every copy.
function jStamp(t){
  const d=new Date(t), p=n=>String(n).padStart(2,'0');
  return d.getFullYear()+'-'+p(d.getMonth()+1)+'-'+p(d.getDate())+'_'+p(d.getHours())+'-'+p(d.getMinutes())+'-'+p(d.getSeconds());
}
export function jEvent(kind,data){ J.events.push({at:Date.now(),kind,...data}); J.dirty=true; }
export function optText(sel){ const o=sel&&sel.selectedOptions&&sel.selectedOptions[0]; return o?o.textContent.trim():''; }
// Every setting that changes what reaches the room, by the name the panel gives
// it. Settings that only apply to the voice in use are listed only while it is.
function jConfig(){
  const tts=!!(ttsBox.checked&&caps.tts), sx=ttsProvider()==='soniox';
  const c={
    'Target languages':langs.join(' + '),
    'Follow the speaker (Auto)':autoFlip,
    'Gate music':autoMode,
    'Talk over music':musicGateSel.value==='loose'?'Loose (let through)':'Tight (muted)',
    'Gate prayer (experimental)':autoPrayer,
    'Input device':optText(deviceSel)||'Default device',
    'Gain':gainEl.value+' dB',
    'Pace':paceName(),
    'Speech-to-text':'Soniox '+sxModel()+' (stream)',
    'Soniox translation':several()&&sonioxWrites()?'a stream for each language':sonioxTranslateWanted(),
    'Tongues gate':(caps.tongue_gate||'drop')+(homeLang?' · home '+homeLang:''),
    'Decision Router':routerOn()?'on · '+(caps.router_model||'gpt-6-luna')+' · threshold '+Math.round(100*(caps.router_th||0.2))+'%'
      +(caps.router_pronoun?' · pronouns '+Math.round(100*caps.router_pronoun)+'%':''):'off',
    'Quote judge':caps.quote_judge||'off',
    'Extra ears':earsEnabled()?(selectedEars().map(n=>earLabels[n]||n).join(', ')||'none'):'off (CT_EARS=0)',
    'Wait for ears':(earWaitMs()/1000).toFixed(1)+' s',
    'Translator':modelSel.value==='none-fast'?'none, fast (Soniox)':modelSel.value,
    'Translator hears the audio':hearOn(),
    'Wall typing':optText(wallWps), 'Wall hold':optText(wallDwell), 'Wall bright':optText(wallHighlight),
    'Wall lines':optText(wallLines), 'Wall size':wallFont()+'%', ...(several()?{'Wall bands':optText(wallBands)}:{}),
    'Website':webSummary(),
    'ProPresenter':!!(caps.propresenter&&ppStream.checked),
    'Speak':tts,
  };
  if(tts){
    c['Voice output']=optText(ttsOutSel)||'This window';
    c['Speech service']=optText(ttsProv)||ttsProv.value;
    c['Voice']=optText(sx?sxVoice:elVoice)||'Default';
    c['Voice model']=sx?sxModelId():elModelId();
    if(sx){ c['Speed']=(speedEl.value/100).toFixed(2)+'×'; c['Tighten pauses']=!!caps.sx_tighten;
            if(caps.sx_voice_mode){ c['Voice mode']=caps.sx_voice_mode; }
            if(caps.sx_voice_mode==='clauses'){ c['Voice delay']=voiceDelayS()+' s'; c['Steady delay']=steadyBox.checked;
              c['When behind']=FIT_NAMES[voiceFitMode()];
              c['Voice tags']=exprTags.checked&&caps.voice_director&&caps.voice_director!=='off'?caps.voice_director:'off'; } }
    else { c['Stability']=Math.round((caps.el_stability??0.5)*100)+'%';
           c['Expression tags']=!!caps.el_expression; c['Stream voice']=!!caps.el_stream;
           if(caps.el_voice_mode){ c['Voice mode']=caps.el_voice_mode; }
           if(caps.el_voice_mode==='clauses'){ c['Voice delay']=voiceDelayS()+' s'; c['Steady delay']=steadyBox.checked;
             c['When behind']=FIT_NAMES[voiceFitMode()];
              c['Voice tags']=exprTags.checked&&caps.voice_director&&caps.voice_director!=='off'?caps.voice_director:'off'; } }
  }
  if(tts && caps.voiceprint) c['Voiceprint match']=matchOn();
  if(caps.record && caps.tts){ c['Record speech']=recBox.checked; c['Auto-save on exit']=recAutoBox.checked; }
  return c;
}
// Before the first Start the panel is still settling (voices and saved picks
// arrive with /caps and /voices), so changes are only tracked from then on.
function jNoteConfig(){
  if(!caps.target_languages.length) return;
  let c; try{ c=jConfig(); }catch{ return; }
  if(J.cfg && J.started){
    let changed=false;
    for(const k of new Set([...Object.keys(J.cfg),...Object.keys(c)]))
      if(J.cfg[k]!==c[k]){ J.events.push({at:Date.now(),kind:'set',key:k,from:J.cfg[k],to:c[k]}); changed=true; }
    if(changed) J.dirty=true;
  }
  J.cfg=c;
}
export function jListen(on){
  jNoteConfig();
  if(on && !J.started){ J.started=Date.now(); J.id='session-'+jStamp(J.started); J.cfg0=J.cfg; }
  if(J.started) jEvent('listen',{on});
  if(!on) jPush();
}
// A change event anywhere in the panel is noted at once; the timer catches what
// moves without one (language menu, Auto, the Router turning itself off).
document.addEventListener('change',()=>setTimeout(jNoteConfig,0),true);
export function jPayload(){
  const lat={};
  for(const [k,st] of Object.entries(LAT)) if(st.win.length){
    const w=[...st.win].sort((a,b)=>a-b); lat[k]={n:st.n,median_ms:Math.round(w[w.length>>1])};
  }
  return {id:J.id, opened:J.opened, started:J.started, saved:Date.now(),
          page:{ua:navigator.userAgent, url:location.href},
          config_start:J.cfg0, config_now:J.cfg, events:J.events, rows:J.rows,
          router:{...RT}, reasons:{...REASONS}, latency_recent:lat, long_tasks:J.long, log:J.log,
          log_n:J.logN};
}
// Now, all of it: before an export, at Stop and as the page is hidden.
export function jPush(flush){ return J.started ? jSync(flush!==false) : Promise.resolve(false); }
setInterval(jNoteConfig,5000);
// ---- the record on the channel (aron/record.py) ----------------------------------
// The server keeps the record; this sends what changed, about once a second. A row
// changes for a while after it is made (its translation, its voice, the ears), so the
// newest JR_NEAR are compared with what was last sent; jTouch names an older one, and
// every JR_ALL_MS all of them are looked at. Sent by place, so a piece sent twice is
// once; a server that does not know the session (it restarted) asks for all of it.
const JR_NEAR=150, JR_ALL_MS=60000, JR_CHUNK=40000;
export let jr={id:null,rows:[],events:0,log:0,head:'',headAt:0,all:0,fresh:true}, jrTouched=new Set(), jrBusy=null;
function jrReset(){ jr={id:J.id,rows:[],events:0,log:0,head:'',headAt:0,all:0,fresh:true}; }
// Every piece that differs from what the server has, in commands small enough to send.
function jrPieces(all){
  const out=[], now=Date.now();
  const p=jPayload(), {events,rows,log,log_n,id,saved,...head}=p;
  const h=JSON.stringify(head);
  let cur={id:J.id}, size=0;
  const flush=()=>{ if(Object.keys(cur).length>1){ out.push(cur); cur={id:J.id}; size=0; } };
  if(jr.fresh){ cur.new=true; }
  if(h!==jr.head && (all||now-jr.headAt>5000||jr.fresh)){ cur.head={...head,saved}; size+=h.length; cur._head=h; }
  else if(all) cur.head={saved};
  const idx=new Set(jrTouched); const from=(all||jr.fresh||now-jr.all>JR_ALL_MS)?0:Math.max(0,J.rows.length-JR_NEAR);
  for(let i=from;i<J.rows.length;i++) idx.add(i);
  for(const i of [...idx].sort((a,b)=>a-b)){
    if(i>=J.rows.length) continue;
    const t=JSON.stringify(J.rows[i]); if(t===jr.rows[i]) continue;
    if(size+t.length>JR_CHUNK) flush();
    (cur.rows||(cur.rows=[])).push([i,JSON.parse(t)]); (cur._rows||(cur._rows=[])).push([i,t]); size+=t.length;
  }
  for(let i=jr.events;i<J.events.length;i++){
    const t=JSON.stringify(J.events[i]);
    if(size+t.length>JR_CHUNK) flush();
    if(!cur.events){ cur.events=[]; cur.events_from=i; }
    cur.events.push(J.events[i]); size+=t.length;
  }
  for(let n=Math.max(jr.log,J.logN-J.log.length);n<J.logN;n++){
    const e=J.log[n-(J.logN-J.log.length)], len=(e.msg||'').length+60;
    if(size+len>JR_CHUNK) flush();
    if(!cur.log){ cur.log=[]; cur.log_from=n; }
    cur.log.push(e); size+=len;
  }
  flush();
  return {out,from};
}
async function jSync(flush,again){
  if(jrBusy){ await jrBusy; if(!flush) return true; }
  let done; jrBusy=new Promise(r=>done=r);
  try{
    if(jr.id!==J.id) jrReset();
    J.dirty=false;
    const {out,from}=jrPieces(flush), id=J.id;
    const touched=[...jrTouched]; jrTouched=new Set();
    for(let k=0;k<out.length;k++){
      const {_rows,_head,...args}=out[k];
      if(flush && k===out.length-1) args.flush=true;
      try{ await chan.cmd('record.put',args); }
      catch(e){
        if(J.id!==id) return false;
        for(const i of touched) jrTouched.add(i);
        J.dirty=true;
        if(/^(unknown|gap)$/.test(e.message) && !again){ jrReset(); done(); jrBusy=null; return jSync(flush,true); }
        if(e.message!=='no answer') log('warn','session record: '+e.message);
        return false;
      }
      if(J.id!==id) return false;
      jr.fresh=false;
      for(const [i,t] of _rows||[]) jr.rows[i]=t;
      if(args.events) jr.events=Math.max(jr.events,args.events_from+args.events.length);
      if(args.log) jr.log=Math.max(jr.log,args.log_from+args.log.length);
      if(_head){ jr.head=_head; jr.headAt=Date.now(); }
    }
    if(from===0) jr.all=Date.now();
    return true;
  }finally{ if(jrBusy){ done(); jrBusy=null; } }
}
setInterval(()=>{ if(J.started && J.dirty && chan.live && !jrBusy) jSync(false); },1000);
// Hidden (minimised, another tab, a phone's lock screen) is often the last
// moment a page gets: push the whole record while a normal request still runs.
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
  J.id=rec.id; J.started=rec.started||Date.now(); J.cfg0=rec.config_start||J.cfg0;
  J.rows=rec.rows; J.events=Array.isArray(rec.events)?rec.events:[];
  if(rec.log_n!=null) J.logN=rec.log_n+J.log.length;      // this page's lines go after the last one's
  const shown=J.rows.filter(r=>r && (r.src || r.tgt)).length;
  for(const r of J.rows.slice(-KEEP_ROWS)) restoreRow(r);     // the panel's share; the record keeps them all
  if(engSnap && engSnap.state && engSnap.state.session===J.id) engView(engSnap);   // the server still has it
  jEvent('resume',{rows:J.rows.length,left:rec.closed||null});
  jPush();                                         // the record is open again (no longer marked closed)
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
// Each language's website, for the record's settings: "English, Română (speech: English)".
function webSummary(){
  if(!caps.publish) return 'not set up';
  const o=laneOut(), name=c=>LANG_NAMES[c]||c;
  return o.text.length||o.speech.length
    ? (o.text.map(name).join(', ')||'no captions')+(o.speech.length?' (speech: '+o.speech.map(name).join(', ')+')':'')
    : 'off';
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
  if(id) chan.cmd('session.new',{id}).catch(e=>log('warn','start fresh: '+e.message));   // not offered again
  transcript.textContent=''; srcRows.clear();
  Object.assign(J,{started:null,id:undefined,rows:[],events:[],cfg0:null,dirty:false});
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
