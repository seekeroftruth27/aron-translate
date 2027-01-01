// The microphone: on, muted, or on Auto, where the server's gates move it for music and for a room
// praying together (aron/mic.py). This page sends what its operator presses, and shows what the
// server says. A mute works at once even where the server does not hear of it: no audio is sent
// until it has (held).
import {$} from './dom.js';
import {chan} from '../shared/chan.js';
import {listening, micGone} from '../shared/capture.js';
import {log} from '../shared/record.js';

let srv=null;                                    // the server's word, null until this run of it has spoken
let shown={mode:'speaking',by:'operator',manual:false}, since=0;    // as this page has it
let ask=null, telling=false, epoch=null;         // pressed here and not taken yet: auto | on | muted
const gated=()=>!srv || srv.gates.music || srv.gates.prayer;
const ours=()=>!!srv && srv.page===chan.client;
/** Muted here, and the server does not know: nothing the microphone hears may reach it. */
export const held=()=>shown.mode!=='speaking' && (!srv || !!ask || (listening && !ours()));

function show(s){
  if(s.mode!==shown.mode) since=performance.now();
  shown={mode:s.mode,by:s.by,manual:s.manual};
  render();
}
export function press(v){
  if(v==='auto' && !gated()) return;
  ask=v;
  show(v==='on' ? {mode:'speaking',by:'operator',manual:gated()}
     : v==='muted' ? {mode:'singing',by:'operator',manual:gated()}
     // A mute by hand becomes the music gate's, to end when someone speaks; without that gate it ends here.
     : {mode:shown.mode==='singing' && srv && !srv.gates.music ? 'speaking' : shown.mode, by:shown.mode==='singing'?'music':shown.by, manual:false});
  settle();
}
// Brings the server and this page to the same: what was pressed here first, then the server's word.
function settle(){
  if(!srv || !chan.live || telling) return;
  if(listening && !srv.page) return tell(false);      // it started again, and has not heard that this page listens
  if(!listening && ours()) return void stopped();      // Stop was pressed while the link was down
  if(!ask) return show(srv);
  const v=ask;
  chan.cmd(v==='auto'?'mic.auto':'mic.set',{t:performance.now(),...(v==='auto'?{}:{mode:v==='on'?'speaking':'singing'})})
    .then(()=>null,e=>e.message).then(why=>{
      if(ask!==v) return;                              // pressed again since: that one goes by itself
      if(why==='no answer') return settle();           // it stands, and goes again: once the link is back, if it is down
      ask=null;
      if(why) log('warn','microphone: '+why);
      if(srv) show(srv);
    });
}
// This page listens. Not fresh: the server is told what the microphone was, by hand here or before
// the server started again.
function tell(fresh){
  telling=true; if(!fresh) ask=null;
  chan.cmd('listen.start',{t:performance.now(),...(fresh?{}:{mic:{...shown,since}})})
    .then(()=>true,e=>{ if(e.message!=='no answer') log('warn','microphone: '+e.message); return e.message==='no answer'; })
    .then(again=>{ telling=false; if(again) settle(); });
}
/** Start: On and Muted stay as they were pressed. On Auto the gates begin again. */
export function started(){ ask=null; render(); if(chan.live) tell(!shown.manual); }
export function stopped(){ render(); if(chan.live) chan.cmd('listen.stop',{t:performance.now()}).catch(()=>{}); }

chan.on('mic.changed',d=>{
  srv=d;
  for(const x of d.did||[]) if(x.kind==='mode')
    log('info','microphone '+(x.mode==='speaking'?'on':'muted')+(x.by==='operator'?' by hand':' ('+x.why+')'));
  if(ask==null) settle(); else render();
});
chan.on('snapshot:mic',d=>{ srv=d; settle(); });
chan.on('welcome',(_,m)=>{ if(m.epoch!==epoch){ epoch=m.epoch; srv=null; } setTimeout(settle,0); });

// ---- the three buttons, and the line that says why ------------------------------------------
const seg=$('micSeg'), of=v=>seg.querySelector('[data-v="'+v+'"]');
for(const v of ['auto','on','muted']) of(v).addEventListener('click',()=>press(v));
function why(){
  const {mode,manual}=shown, g=srv?srv.gates:{}, hears=srv?srv.hears:'';
  if(!listening) return mode==='speaking'?'':'Muted. Choose On to have it heard.';
  if(micGone()) return 'The microphone is not plugged in.';
  if(srv && srv.deaf.some(k=>g[k])) return 'Áron cannot tell music from speech just now: use On and Muted.';
  if(mode!=='speaking'){
    if(manual || shown.by==='operator') return srv && srv.held_back ? 'Someone is speaking, and the microphone is muted.'
      : gated() ? 'Muted until you choose Auto or On.' : 'Muted until you choose On.';
    return mode==='prayer' ? 'Muted while the room prays together. One person speaking brings it back.'
                           : 'Muted for the music. Speech brings it back.';
  }
  if(manual && hears && g[hears]) return (hears==='music'?'Music':'The room is praying together')+', and the microphone stays on. Choose Auto to have it muted.';
  if(hears==='music') return g.music?'Music. It is muted if it goes on.':'Music.';
  if(hears==='prayer') return g.prayer?'The room is praying together. It is muted if it goes on.':'The room is praying together.';
  return aside || 'Listening.';
}
let aside='';
/** What to say in that line while there is nothing to say of the microphone. */
export function sayAside(text){ if(text!==aside){ aside=text; render(); } }
export function render(){
  const {mode,manual}=shown, muted=mode!=='speaking', any=gated();
  const now=any && !manual ? 'auto' : muted ? 'muted' : 'on';
  for(const v of ['auto','on','muted']) of(v).setAttribute('aria-pressed',v===now?'true':'false');
  of('auto').hidden=!any;
  of('auto').classList.toggle('nudge',!!(srv&&srv.nudge)); of('on').classList.toggle('nudge',!!(srv&&srv.held_back));
  $('heard').classList.toggle('held',muted||micGone());
  const text=why(); if($('heardTxt').textContent!==text) $('heardTxt').textContent=text;
}
/** Is what the microphone hears translated now? */
export const open=()=>shown.mode==='speaking';
render();
