// The operator page's voices (shared/player.js): a player for each output that a language is spoken on, as the
// table in Settings › Voice has them (places.js); the voice's light, and how far behind it is.
import {driftEl, ttsBox} from './dom.js';
import {LANG_NAMES, listed} from './caps.js';
import {idOf, named} from './devices.js';
import {langs} from './languages.js';
import {first, makePlayer, SINK_OK} from '../shared/player.js';
import {setLight} from './lights.js';
import {plan} from './settings.js';

export * from '../shared/player.js';

const uses=out=>Object.values(plan.room?.speakers||{}).includes(out);
const behind=new Map();                                    // how far, and the speed it catches up at, by output
function lend(p){
  const out=p.name;
  Object.assign(p.page,{
    plan:()=>plan, on:()=>ttsBox.checked && named && uses(out), replays:()=>true,
    who:()=>voices().length<2 ? '' : listed(langs.filter(c=>plan.room.speakers[c]===out).map(c=>LANG_NAMES[c]||c)),
    output:()=>idOf(out)||'', away:()=>SINK_OK && idOf(out)===null ? out : '',
    light:(state,text)=>setLight('tts',state,text),
    drift(d,rate){ behind.set(out,[d,rate]); showDrift(); },
  });
  return p;
}
const made=new Map([['',lend(first)]]);
/** The voice on an output, by the name the table has it under. */
export function playerOf(out){
  out=out||'';
  if(!made.has(out)){ const p=lend(makePlayer(out)); made.set(out,p); p.resetAudioTickets(); }
  return made.get(out);
}
/** ... and the one that says a language: on this computer's own output, where it has none. */
export const playerFor=lang=>playerOf(plan.room?.speakers?.[lang]);
/** A caption's voice, on its output; onEnd(clips) when it is over. Its place among the others there is taken now. */
export function speak(cap,out,el,onEnd){ const p=playerOf(out); p.capOpen(cap,p.openAudioTicket(el),onEnd); }
export const voices=()=>[...made.values()].filter(p=>uses(p.name));
/** The table is another one: each output has its player, in front of the operator who picked it (a browser opens no
 *  media in a window that is behind another), and one that no language is on any more falls silent. */
export function layVoices(){
  for(const out of Object.values(plan.room?.speakers||{})) playerOf(out);
  for(const p of made.values()) if(!uses(p.name)) p.hush();
}
export function resetVoices(){ layVoices(); for(const p of made.values()) p.resetAudioTickets(); }
export function hushVoices(){ for(const p of made.values()) p.hush(); }
export function unmarkVoices(){ for(const p of made.values()) p.clearSpeaking(); }

// The one that is the furthest behind.
function showDrift(){
  const [d,rate]=[...behind].filter(([out])=>uses(out)).map(x=>x[1]).sort((a,b)=>b[0]-a[0])[0]||[0,1], p=plan.playback||{};
  driftEl.textContent = d>1.5 ? '♪ +'+d.toFixed(0)+'s'+(rate>1?' ×'+rate:'') : '';
  driftEl.style.color = d>p.drop_at?'var(--danger-text)':d>p.rate_steps?.[1]?.[0]?'var(--warn)':'var(--text-2)';
}

// Two notes, to hear which output a name is: no voice is made for it.
let chime='';
function notes(){
  const rate=24000, n=rate*.7|0, wav=new DataView(new ArrayBuffer(44+2*n)), put=(at,s)=>[...s].forEach((c,i)=>wav.setUint8(at+i,c.charCodeAt(0)));
  put(0,'RIFF'); wav.setUint32(4,36+2*n,true); put(8,'WAVEfmt '); wav.setUint32(16,16,true); wav.setUint16(20,1,true); wav.setUint16(22,1,true);
  wav.setUint32(24,rate,true); wav.setUint32(28,2*rate,true); wav.setUint16(32,2,true); wav.setUint16(34,16,true); put(36,'data'); wav.setUint32(40,2*n,true);
  for(let i=0;i<n;i++){ const t=i/rate, s=t%.35; wav.setInt16(44+2*i,Math.sin(2*Math.PI*(t<.35?660:880)*t)*Math.min(1,s*60)*Math.exp(-5*s)*9000,true); }
  return URL.createObjectURL(new Blob([wav],{type:'audio/wav'}));
}
export function testOutput(out){
  const a=new Audio(chime=chime||notes());
  return playerOf(out).applySink(a).then(()=>a.play());
}
