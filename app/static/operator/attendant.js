// The Bible attendant (Settings › Wall › Attendant, scripts/verse_detect.py): its switch, and
// the verse pill in the header.
import {$} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {saveSettings} from './settings.js';

let chanAtt={on:false};
const chanFeed=events=>takeFeed({...chanAtt,seq:events.length?events[events.length-1].seq:verseSeq,events});
chan.on('snapshot:attendant',d=>{
  chanAtt=d.status;
  if(d.events.length && d.events[d.events.length-1].seq<verseSeq) verseSeq=0;    // the server restarted
  chanFeed(d.events.filter(e=>e.seq>verseSeq));
});
chan.on('attendant.state',d=>{ chanAtt=d; chanFeed([]); });
chan.on('attendant.event',e=>chanFeed([e]));
// The Attendant's pill: follows the attendant topic's state events (scripts/verse_detect.py).
//   armed  (amber, dashed) -- a passage is in view: cited, named, or alluded to.
//   active (green)         -- he is reading it, verse by verse ("Paused" through an
//                             aside), or asked for it on the screen (pulsing).
//   idle                   -- the reading is over: the pill fades and goes.
// Nothing is sent anywhere from here: it is for the operator to act on.
const VERSE_FADE_MS=20000;
export let verseSeq=0, verseCur=null, attendant=false, attStatus=null;
export function savedAttendant(on){ attendant=!!on; }    // as the page opens (loadSettings)
// Settings › Wall › Attendant: the switch is saved with the other settings and
// told to the server at load and on each change; the line under it says what
// the server has (which models) or why it could not start.
export function renderAttendant(st){
  if(st) attStatus=st;
  st=attStatus||{};
  $('attendant').checked=attendant;
  $('attHelp').textContent=!attendant ? 'Off. Names the verse cited or read.'
    : st.on ? 'On · '+st.how : st.err ? 'Not running: '+st.err : 'Starting…';
  if(!attendant || !st.on){ $('versePill').classList.add('hide'); verseCur=null; }
}
export async function sendAttendant(){
  try{
    const r=await fetch('/verse',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action:'enable',on:attendant})});
    renderAttendant(await r.json());
  }catch(e){ renderAttendant({err:'the server did not answer'}); }
}
$('attendant').addEventListener('change',()=>{
  attendant=$('attendant').checked;
  saveSettings(); renderAttendant(); sendAttendant();
  log('info','Attendant '+(attendant?'ON (experimental)':'OFF'));
});
function showVerse(){
  const pill=$('versePill'), v=verseCur, now=Date.now();
  if(!v || (v.idleAt && now>v.idleAt+VERSE_FADE_MS)){ pill.classList.add('hide'); return; }
  pill.classList.remove('hide');
  pill.classList.toggle('strong',v.state==='active');
  pill.classList.toggle('alert',v.state==='alert' && !v.idleAt);
  pill.classList.toggle('req',v.why==='request' && now<v.since+60000);
  pill.classList.toggle('stale',!!v.idleAt);
  $('verseRef').textContent=v.local||v.ref||'(nothing named yet)';
  $('verseWhy').textContent=v.idleAt?'Done':v.state==='armed'?(v.imminent?'Reading next':v.why==='allusion'?'Allusion':'Cited')
    :v.why==='request'?'Requested':v.paused&&now-v.pausedAt>1500?'Paused':v.corrected?'Reading · not '+v.corrected:'Reading';
  pill.title=v.state==='alert'&&!v.idleAt ? 'Attendant — alert: he sounds about to quote or cite Scripture'
    : 'Attendant — '+(v.idleAt?'finished':v.state)+': '+(v.ref||'')
    +(v.corrected?'\nHe named '+v.corrected+'; the words are from '+v.ref+'.':'')
    +(v.spoken?'\n“'+v.spoken+'”':'')+'\nClick to copy the reference.';
}
function takeVerse(e){
  if(e.type!=='state') return;
  const now=Date.now();
  if(e.state==='idle'){
    if(verseCur && verseCur.state==='alert') verseCur=null;      // an alert that came to nothing: gone
    else if(verseCur) verseCur.idleAt=now;
    return;
  }
  // "Paused" shows only once a pause has lasted 1.5 s: the tracker can hear a
  // breath as an aside, and a label flickering Paused/Reading is noise
  const pausedAt=e.paused?(verseCur&&verseCur.paused?verseCur.pausedAt:now):0;
  verseCur={state:e.state, why:e.why, ref:e.ref, local:e.local, paused:!!e.paused, pausedAt, imminent:!!e.imminent,
            spoken:e.spoken, corrected:e.corrected_from||(verseCur&&verseCur.state===e.state&&verseCur.ref&&e.ref
              &&verseCur.ref.split(':')[0]===e.ref.split(':')[0]?verseCur.corrected:null), since:(verseCur&&verseCur.why===e.why&&verseCur.state===e.state)?verseCur.since:now};
  if(e.why==='request') log('warn','Attendant: REQUESTED '+(e.local||e.ref||'nothing named yet')+(e.spoken?' — “'+e.spoken+'”':''));
  else if(e.state==='active' && e.was!=='active') log('info','Attendant: reading '+(e.local||e.ref));
}
// What the channel sent.
function takeFeed(d){
  if(!attendant) return;
  if(!!d.on!==!!(attStatus&&attStatus.on)) renderAttendant(d);
  if(!d.on) return;
  if(d.seq<verseSeq) verseSeq=0;              // the server restarted
  for(const e of d.events||[]){ verseSeq=Math.max(verseSeq,e.seq); takeVerse(e); }
  showVerse();
}
$('versePill').addEventListener('click',()=>{
  if(!verseCur) return;
  const r=verseCur.local||verseCur.ref; if(!r) return;
  try{ navigator.clipboard.writeText(r); log('info','Copied '+r); }catch(e){}
});
setInterval(()=>{ if(verseCur) showVerse(); },250);   // its labels fade with time
