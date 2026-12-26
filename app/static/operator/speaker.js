// Who is speaking, by voiceprint (Settings › Voice › Voiceprint match). The server hears this page's
// microphone (aron/sound.py) and holds each 4 s of speech against the voiceprints it keeps, one for
// each speaker captured or learned (aron/speaker.py). With Voiceprint match on, the server speaks his
// lines in his voice, and the strip under the buttons names it.
//
// The server makes the print of a capture (voice.js) and of Learn (up to 30 s of him, until Stop)
// too. The operator names each speaker and chooses, in the table under Capture, the ElevenLabs
// and the Soniox voice that speak for him. The table is kept on the server (voiceprints.json), so
// it is there next Sunday; prints and the room's audio stay on this computer.
import {$} from './dom.js';
import {log} from './diag.js';
import {caps} from './caps.js';
import {plan, renderStrip, saveSettings} from './settings.js';
import {captureClip, encodeWAV, ttsProvider} from './voice.js';

const LEARN_SECS=30, LEARN_MIN_S=12;
let speakers=[], learnCtl=null;
export let hearing={who:null, prints:0};
const lists={elevenlabs:null, soniox:null};   // the voices on offer, for the table

export async function speakersStart(){
  reflectMatch();
  if(!caps.voiceprint) return;
  await refreshPrints();
  if(speakers.length) voicesChanged();
}
// The print of a capture or a Learn: {print, speech_s, of_s}. With too little speech in it
// (a song under the take, a quiet room) print is null.
export async function printOfClip(clip){
  const r=await fetch('/voiceprints/measure',{method:'POST',headers:{'Content-Type':'audio/wav'},body:encodeWAV(clip.samples,clip.rate)});
  const d=await r.json();
  if(!r.ok||d.error) throw new Error(d.error||('HTTP '+r.status));
  return d;
}
// A new speaker: his print and the voices that speak for him ({elevenlabs, soniox}: a capture's
// own voice; none for a Learn, chosen in the table after). The server names him by the date and
// time until the operator renames him in the table: never after a voice, which would read as
// Áron having recognised whose voice it is.
export async function savePrint(got,from,voices){
  const d=await vpCall('POST',{print:got.print,speech_s:got.speech_s,from,voices:voices||{}});
  return d.id;
}
// A new speaker's name box, ready to be typed over.
function renameNew(id){
  const box=[...($('printRows')?.querySelectorAll('tr')||[])].find(r=>r.dataset.id===id)?.querySelector('input');
  if(box){ box.focus(); box.select(); }
}
async function vpCall(method,body,query){
  const r=await fetch('/voiceprints'+(query||''),{method,headers:{'Content-Type':'application/json'},
                                                  body:body?JSON.stringify(body):undefined});
  const d=await r.json();
  if(!r.ok||d.error) throw new Error(d.error||('HTTP '+r.status));
  speakers=d.speakers||[];
  reflectMatch();
  return d;
}
export async function refreshPrints(){
  try{ const d=await (await fetch('/voiceprints')).json(); speakers=d.speakers||[]; }catch{}
  reflectMatch();
}
// Both services' voices, for the table's columns (the picker above loads only the one in use).
export async function voicesChanged(){
  if(!caps.voiceprint) return;
  await Promise.all(['elevenlabs','soniox'].map(async p=>{
    try{ const d=await (await fetch('/voices'+(p==='soniox'?'?provider=soniox':''))).json(); lists[p]=d.voices||[]; }
    catch{ lists[p]=lists[p]||[]; }
  }));
  renderTable();
}

// ---- who is speaking: the server's word (the status part "hearing") ------------------------
export function matchOn(){ return !!plan.voice?.match; }
export function takeHearing(v){
  hearing=v||{who:null, prints:0};
  reflectMatch();
}
/** Who is spoken in a voice of their own now, or ''. */
export function ownVoice(){ return matchOn() && hearing.who && hearing.voices?.[ttsProvider()] ? hearing.who : ''; }
export function reflectMatch(){
  const help=$('matchHelp'), wrap=$('printWrap');
  renderStrip();
  if(wrap) wrap.style.display=caps.voiceprint?'':'none';
  renderTable();
  if(!help) return;
  help.textContent=hearing.who?'Hearing '+hearing.who+(matchOn()&&!ownVoice()?' (no '+PROV[ttsProvider()]+' voice chosen)':'')
    :'Recognizes the speaker and switches to their voice';
}
const PROV={elevenlabs:'ElevenLabs', soniox:'Soniox'};

// ---- the table: each speaker, his name, and the voice from each service that speaks for him ---
const el=(tag,props,...kids)=>{ const e=Object.assign(document.createElement(tag),props||{}); e.append(...kids); return e; };
function when(added){
  const d=added?new Date(added):null;
  return d&&!isNaN(d)?d.toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'}):'';
}
function voiceCell(sp,p){
  const td=el('td',{className:p==='soniox'?'sx':'el'}); td.dataset.label=PROV[p]+' voice';
  const sel=el('select',{}); sel.setAttribute('aria-label',PROV[p]+' voice for '+sp.name);
  sel.append(el('option',{value:'',textContent:'— none —'}));
  const have=sp.voices&&sp.voices[p]||'';
  let found=!have;
  for(const v of lists[p]||[]){
    if(!v.voice_id) continue;
    sel.append(el('option',{value:v.voice_id,textContent:(v.cloned?'◉ ':'')+v.name}));
    if(v.voice_id===have) found=true;
  }
  if(!found) sel.append(el('option',{value:have,textContent:lists[p]?'(not on this account)':'…'}));
  sel.value=have;
  sel.addEventListener('change',()=>change(sp,{voices:{[p]:sel.value||null}}));
  td.append(sel);
  return td;
}
async function change(sp,body){
  try{ await vpCall('PATCH',{id:sp.id,...body}); }
  catch(err){ say('Not changed: '+err.message); log('warn','voiceprint: '+err.message); renderTable(true); }
}
async function forget(sp){
  if(!confirm('Forget '+sp.name+' and their voiceprint?')) return;
  try{ await vpCall('DELETE',null,'?id='+encodeURIComponent(sp.id)); say('Forgot '+sp.name+'.'); }
  catch(err){ say('Not forgotten: '+err.message); }
}
const say=t=>{ const m=$('printMsg'); if(m) m.textContent=t||''; };
let tableDirty=false;
export function renderTable(force){
  const body=$('printRows');
  if(!body) return;
  const prov=ttsProvider();
  ($('printTable')?.querySelectorAll('th')||[]).forEach((th,i)=>th.classList.toggle('on',(i===1&&prov==='elevenlabs')||(i===2&&prov==='soniox')));
  // Not under the operator's hands: a name being typed is rebuilt once it is left.
  if(!force && body.contains(document.activeElement) && document.activeElement.tagName==='INPUT'){ tableDirty=true; return; }
  tableDirty=false;
  const rows=[];
  if(!speakers.length){
    rows.push(el('tr',{},el('td',{className:'none',colSpan:4,
      textContent:'No speakers yet'})));
  }
  for(const sp of speakers){
    const name=el('input',{className:'vpname',type:'text',value:sp.name,maxLength:80,spellcheck:false,title:sp.name});
    name.setAttribute('aria-label','Speaker’s name');
    name.addEventListener('keydown',e=>{ if(e.key==='Enter') name.blur(); if(e.key==='Escape'){ name.value=sp.name; name.blur(); } });
    name.addEventListener('blur',()=>{
      const v=name.value.replace(/\s+/g,' ').trim();
      if(!v){ name.value=sp.name; }
      else if(v!==sp.name){ change(sp,{name:v}); return; }
      if(tableDirty) renderTable();
    });
    const bits=[sp.from==='capture'?'from a capture':sp.from==='learn'?'learned':'',
                sp.speech_s?Math.round(sp.speech_s)+' s of speech':'', when(sp.added)].filter(Boolean);
    const x=el('button',{type:'button',className:'btn ico sm',textContent:'×',title:'Forget '+sp.name+' and their voiceprint'});
    x.setAttribute('aria-label','Forget '+sp.name);
    x.addEventListener('click',()=>forget(sp));
    const tr=el('tr',{className:hearing.id===sp.id?'heard':''},
      el('td',{className:'who'},name,el('div',{className:'meta',textContent:bits.join(' · ')})),
      voiceCell(sp,'elevenlabs'), voiceCell(sp,'soniox'), el('td',{className:'x'},x));
    tr.dataset.id=sp.id;
    tr.firstChild.dataset.label='Speaker · CAM++ voiceprint';
    rows.push(tr);
  }
  body.replaceChildren(...rows);
}

// ---- Learn: up to LEARN_SECS of one speaker, until Stop; then his name ---------------------------
export async function learnVoice(){
  const btn=$('printLearn');
  if(learnCtl){ learnCtl.stopped=true; learnCtl.stop&&learnCtl.stop(); return; }   // Stop: what was heard so far is used
  learnCtl={};
  btn.classList.add('on'); btn.textContent='Stop';
  const recent=[];
  let clip;
  try{
    clip=await captureClip(LEARN_SECS,(t,peak,cp)=>{
      recent.push([t,cp]); while(recent.length&&recent[0][0]<t-1) recent.shift();
      const level=Math.max(...recent.map(r=>r[1]));
      say(`Listening… ${Math.max(0,LEARN_SECS-t).toFixed(0)} s left · `
          +(level<0.01?'no sound is coming in: check Settings › Mic › Input':'sound is coming in')
          +(t>=LEARN_MIN_S?' · you can stop now':''));
    },learnCtl);
  }catch(err){
    say('Microphone error: '+(err&&err.message||err)); log('warn','voiceprint Learn: '+(err&&err.message||err));
    return;
  }finally{ learnCtl=null; btn.classList.remove('on'); btn.textContent='Learn a speaker'; }
  try{
    btn.disabled=true;
    say('Making the voiceprint…');
    const got=await printOfClip(clip);
    if(!got.print){ say(`Only ${Math.round(got.speech_s)} s of speech in ${Math.round(got.of_s)} s (it needs ${LEARN_MIN_S} s): try again while they speak`); return; }
    const id=await savePrint(got,'learn',{});
    if(!lists.soniox || !lists.elevenlabs) voicesChanged();
    const sp=speakers.find(x=>x.id===id), name=sp?sp.name:'';
    say(`Learned from ${Math.round(got.speech_s)} s of speech. Type the speaker’s name and choose a voice.`);
    log('info','voiceprint learned: '+name+' ('+Math.round(got.speech_s)+' s of speech)');
    renameNew(id);
  }catch(err){
    say('Learn failed: '+(err&&err.message||err));
    log('warn','voiceprint: '+(err&&err.message||err));
  }finally{ btn.disabled=false; }
}

const box=$('voiceprintMatch');
if(box) box.addEventListener('change',saveSettings);
$('ttsProv')?.addEventListener('change',reflectMatch);       // which column speaks
$('printLearn')?.addEventListener('click',learnVoice);
