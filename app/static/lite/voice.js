// The voice: this page plays what the server says (shared/player.js), and here the operator turns
// it on and picks who speaks. The voices are the services' own: Lite clones none.
import {$, el, tip} from './dom.js';
import {lineOf, onCaption, ours} from './captions.js';
import {caps, menu, nameOf, onSettings, pair, plan, set, values} from './settings.js';
import {chan} from '../shared/chan.js';
import {engineSocket, listening} from '../shared/capture.js';
import {log} from '../shared/record.js';
import {outs} from './devices.js';
import {applySink, capOpen, first, openAudioTicket, page} from '../shared/player.js';

const CATCHING_UP_S=15;                          // this much still to say: the button says so
let behind=0;
Object.assign(page,{
  plan:()=>plan, on:()=>!!values.tts, output:()=>outs.sel.value, away:()=>outs.away,
  drift(d){ const was=behind>CATCHING_UP_S; behind=d; if(was!==(d>CATCHING_UP_S)) render(); },
});

// ---- playing it: one page does, the one that listens, or the room would hear it twice ----------
onCaption((c,line)=>{
  if(c.voice && !c.voiced && ours()) capOpen(c.voice,openAudioTicket(line),()=>{});
});
// A line translated again: its place among the voices is taken as it is sent, before its caption.
chan.on('transcript.voice',d=>{ if(ours()) capOpen(d.voice,openAudioTicket(lineOf(d.n,d.lang)),()=>{}); });
// What the server paces the voice by, and only the loudspeaker knows.
setInterval(()=>{
  if(!listening || !engineSocket() || !values.tts || !caps.tts) return;
  chan.sensor('voice.player',first.told());
},500);

// ---- the button ------------------------------------------------------------------------------
$('voiceBtn').addEventListener('click',async()=>{
  const on=!values.tts;
  if(await set({tts:on}) && on && !outs.sel.value)
    tip('The voice plays on this computer. Use headphones, or a speaker the microphone cannot hear.');
});
export function render(){
  $('voiceBtn').hidden=$('voiceSec').hidden=!caps.tts;
  $('voiceBtn').setAttribute('aria-pressed',values.tts?'true':'false');
  $('voiceState').textContent=!values.tts?'Off':outs.away?'Not plugged in':behind>CATCHING_UP_S?'Catching up':'On';
}
onSettings(()=>{ render(); picked(); });

// ---- who speaks --------------------------------------------------------------------------------
const pick=$('voicePick'), lists={};             // what each service offers, as /voices has it
let tried=false;
const service=()=>values.ttsProv==='soniox'?'soniox':'elevenlabs';
const chosen=()=>(service()==='soniox'?values.sxVoice:values.elVoice) || lists[service()]?.default?.voice_id || '';
/** The voices on offer, asked for when Settings is opened. */
export async function loadVoices(){
  const want=[...new Set((menu.voices||[]).map(v=>v.provider))].filter(p=>!lists[p]);
  await Promise.all(want.map(async p=>{
    try{
      const d=await (await fetch('/voices?provider='+p)).json();
      if((d.voices||[]).length) lists[p]=d;
      if(d.error) log('warn','voices of '+p+': '+d.error);
    }catch(e){ log('warn','voices of '+p+': '+e.message); }
  }));
  tried=true; fill();
}
function fill(){
  const groups=[], both=lists.soniox&&lists.elevenlabs, add=(name,p,vs)=>{ if(vs.length) groups.push([name,p,vs]); };
  const sx=(lists.soniox?.voices||[]).filter(v=>!v.cloned), of=g=>sx.filter(v=>(v.gender||'').toLowerCase()===g);
  const who=both?'Soniox · ':'';
  add(who+'women','soniox',of('female')); add(who+'men','soniox',of('male'));
  add(both?'Soniox':'Voices','soniox',sx.filter(v=>!['female','male'].includes((v.gender||'').toLowerCase())));
  add('ElevenLabs','elevenlabs',(lists.elevenlabs?.voices||[]).filter(v=>!v.cloned));
  pick.replaceChildren(...groups.map(([name,p,vs])=>{
    const g=el('optgroup'); g.label=name;
    g.append(...vs.map(v=>{ const o=new Option(v.name,p+'|'+v.voice_id); if(v.description) o.title=v.description; return o; }));
    return g;
  }));
  picked();
}
function picked(){
  const id=chosen(), value=service()+'|'+id, none=!Object.keys(lists).length;
  if(none) pick.replaceChildren(new Option('The usual voice',value));
  else if(id && ![...pick.options].some(o=>o.value===value))  // named in .env: a voice of the church's own
    pick.prepend(new Option(lists[service()]?.default?.voice_id===id?lists[service()].default.name:'The voice picked',value));
  pick.disabled=none; pick.value=value;
  $('voiceHelp').textContent=pick.selectedOptions[0]?.title||(none && tried?'The voices could not be listed. Open Settings again to try once more.':'');
  $('voiceTest').disabled=!id;
}
pick.addEventListener('change',()=>{
  const [p,id]=pick.value.split('|');
  set(p==='soniox'?{ttsProv:'soniox',sxVoice:id}:{ttsProv:'eleven_v4_turbo',elVoice:id});
});
// Listen: a greeting in each of the two languages, one after the other (aron/service.py, SOUNDCHECK).
const heard=d=>new Promise(done=>{
  const a=new Audio('data:'+d.mime+';base64,'+d.audio);
  a.onended=a.onerror=done; applySink(a).finally(()=>a.play().catch(done));
});
$('voiceTest').addEventListener('click',async()=>{
  const b=$('voiceTest'), said=new Set(); b.disabled=true;
  try{
    for(const lang of pair()){
      const r=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({soundcheck:chosen(),target_lang:lang})}), d=await r.json();
      if(d.audio && !said.has(d.language)){ said.add(d.language); await heard(d); }
      else if(!d.audio) $('voiceHelp').textContent=d.error||'This voice does not speak '+nameOf(lang)+'.';
    }
  }catch(e){ $('voiceHelp').textContent='Not heard: '+e.message; }
  finally{ b.disabled=false; }
});
