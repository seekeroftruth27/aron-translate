// Who is speaking, by voiceprint (Settings › Voice › Voiceprint match). The voiceprint model
// (/models/voiceprint-campp.onnx: CAM++, its filterbank built in, 512 numbers a print) runs over
// every 4 s of the room that YAMNet calls speech, and the print goes to the server as a reading;
// the server holds it against the voiceprints it keeps, one for each voice a speaker was captured
// or taught into, and says whose voice it is (aron/speaker.py). The page names him at the top
// either way; with Voiceprint match on, the server speaks his lines in his voice.
//
// The same model makes the print of a capture (voice.js) and of Learn (up to 30 s of him, until
// Stop). The operator names each speaker and chooses, in the table under Capture, the ElevenLabs
// and the Soniox voice that speak for him. The table is kept on the server (voiceprints.json), so
// it is there next Sunday; prints and the room's audio stay on this computer.
import {$} from './dom.js';
import {chan} from './chan.js';
import {log} from './diag.js';
import {caps} from './caps.js';
import {setDot} from './lights.js';
import {yamOver, yamScores} from './sensors.js';
import {plan, saveSettings} from './settings.js';
import {captureClip, ttsProvider} from './voice.js';

const SR=16000, WIN=4*SR, HOP=2*SR, SCALE=256, LEARN_SECS=30, LEARN_MIN_S=12;
// As the server counts a reading (aron/speaker.py): YAMNet's speech, not its music, and not near silence.
const SPEECH=0.5, MUSIC=0.5, QUIET_DB=-50;
export let vpSession=null, vpState='idle', vpMs=0;
let ring=new Float32Array(WIN), w=0, filled=0, since=0, busy=false;
// The model runs in a worker (speaker-worker.js) where there is one; on this thread otherwise.
let worker=null, wid=0;
const waiting=new Map();
let rs={pos:0, acc:0, n:0};
let speakers=[], hearing={who:null, prints:0}, learnCtl=null;
const lists={elevenlabs:null, soniox:null};   // the voices on offer, for the table

function startWorker(url){
  return new Promise((resolve,reject)=>{
    const wk=new Worker('/static/operator/speaker-worker.js');
    wk.onmessage=e=>{
      const m=e.data;
      if(m.ready){ worker=wk; resolve(); return; }
      if(m.loadError){ wk.terminate(); reject(new Error(m.loadError)); return; }
      const job=waiting.get(m.id); if(!job) return;
      waiting.delete(m.id);
      if(m.error) job.reject(new Error(m.error)); else { vpMs=m.ms; job.resolve(m.print); }
    };
    wk.onerror=e=>{ wk.terminate(); reject(new Error(e.message||'the voiceprint worker did not start')); };
    wk.postMessage({load:url, wasm:'/vad/'});
  });
}
let loading;
export function vpLoad(){
  if(vpState==='ready' || !caps.voiceprint) return;
  if(vpState!=='loading') loading=loadVoiceprint();
  return loading;
}
async function loadVoiceprint(){
  vpState='loading';
  const url='/models/'+caps.voiceprint;
  try{
    if(typeof Worker!=='undefined'){
      try{ await startWorker(url); }
      catch(err){ log('warn','voiceprint worker: '+err.message+' — the model runs on the page instead'); }
    }
    if(!worker){
      if(!window.ort) throw new Error('no onnxruntime');
      vpSession=await ort.InferenceSession.create(url);
    }
    vpState='ready';
    log('ok','voiceprint model ready (CAM++'+(worker?', in a worker':'')+')');
  }catch(err){
    vpState='error';
    log('warn','voiceprint model unavailable: '+err.message+' — Voiceprint match cannot tell who is speaking');
  }
  reflectMatch();
}
export async function vpStart(){
  reflectMatch();
  if(!caps.voiceprint) return;
  await refreshPrints();
  // With nobody enrolled, load the model during the first Learn or Capture.
  if(!speakers.length && !hearing.prints && !matchOn()) return;
  voicesChanged();
  await vpLoad();
}
export function vpReset(){ w=0; filled=0; since=0; rs={pos:0, acc:0, n:0}; }

// To 16 kHz: the mean of the samples in each 1/16000 s, at any rate (48 kHz: each 3, as YAMNet's
// feed does; 44.1 kHz: 2 or 3, still 16000 a second -- the voice's pitch is the print).
function step(r,x,out){
  r.acc+=x; r.n++; r.pos+=1;
  if(r.pos>=r.step){ r.pos-=r.step; out(r.acc/r.n); r.acc=0; r.n=0; }
}
export function vpFeed(frame,rate){
  if(vpState!=='ready') return;
  rs.step=rate/SR;
  for(let i=0;i<frame.length;i++) step(rs,frame[i],v=>{
    ring[w]=v; w=(w+1)%WIN;
    if(filled<WIN) filled++;
    if(++since>=WIN && filled>=WIN){ since=0; vpRun(); }
  });
}
function to16k(samples,rate){
  const out=new Float32Array(Math.floor(samples.length*SR/rate)+1); let n=0;
  const r={pos:0, acc:0, n:0, step:rate/SR};
  for(let i=0;i<samples.length;i++) step(r,samples[i],v=>{ out[n++]=v; });
  return out.subarray(0,n);
}
const rmsDb=x=>{ let s=0; for(let i=0;i<x.length;i++) s+=x[i]*x[i]; return 10*Math.log10(s/Math.max(1,x.length)+1e-12); };
// A reading's print as int8, round(x*256): 512 bytes, base64 (the server's speaker.decode).
export function quant(p){
  const q=new Int8Array(p.length);
  for(let i=0;i<p.length;i++) q[i]=Math.max(-127,Math.min(127,Math.round(p[i]*SCALE)));
  let s=''; const u=new Uint8Array(q.buffer);
  for(let i=0;i<u.length;i++) s+=String.fromCharCode(u[i]);
  return btoa(s);
}
// A print of 16 kHz samples. `wav` is handed to the worker: it is not used here again.
async function embed(wav){
  if(worker) return new Promise((resolve,reject)=>{
    const id=++wid; waiting.set(id,{resolve,reject});
    worker.postMessage({id, run:wav},[wav.buffer]);
  });
  const t0=performance.now();
  const out=await vpSession.run({[vpSession.inputNames[0]]:new ort.Tensor('float32',wav,[1,wav.length])});
  vpMs=performance.now()-t0;
  return out[vpSession.outputNames[0]].data;
}
// Every 4 s of the room: speech, by YAMNet over the same 4 s, or no reading (and no run). A run
// still going when the next is due means the machine is at its limit: that one is skipped.
async function vpRun(){
  if(vpState!=='ready' || busy) return;
  const heard=yamOver(4000);
  if(!heard || heard.speech<SPEECH || heard.music>=MUSIC) return;
  const wav=new Float32Array(WIN);
  for(let i=0;i<WIN;i++) wav[i]=ring[(w+i)%WIN];
  const db=rmsDb(wav);
  if(db<=QUIET_DB) return;
  busy=true;
  try{
    const p=await embed(wav);
    chan.sensor('voiceprint',{p:quant(p), speech:+heard.speech.toFixed(2), music:+heard.music.toFixed(2), db:+db.toFixed(1)},
                performance.now());
  }catch(err){
    log('warn','voiceprint run failed: '+err.message);
  }finally{ busy=false; }
}
// A capture or a Learn: 30 s of the speaker -> {print (unit, the mean of its speech), speech_s, of_s}.
// 4 s windows every 2 s; YAMNet says which are speech. Too little speech (a song under the take,
// a quiet room) is said, and no print is made of it.
export async function printOfClip(samples,rate){
  if(vpState!=='ready') throw new Error('the voiceprint model is not loaded');
  while(busy) await new Promise(r=>setTimeout(r,50));
  busy=true;
  try{
    const x=to16k(samples,rate), frames=await yamScores(x);
    const sum=new Float64Array(512); let k=0;
    for(let a=0;a+WIN<=x.length;a+=HOP){
      const fr=frames.filter(f=>f.at>=a && f.at+15600<=a+WIN);
      const sp=fr.reduce((s,f)=>s+f.speech,0)/Math.max(1,fr.length), mu=fr.reduce((s,f)=>s+f.music,0)/Math.max(1,fr.length);
      const win=x.subarray(a,a+WIN);
      if(!fr.length || sp<SPEECH || mu>=MUSIC || rmsDb(win)<=QUIET_DB) continue;
      const p=await embed(new Float32Array(win));
      for(let i=0;i<512;i++) sum[i]+=p[i];
      k++;
    }
    const speech_s=k?4+(k-1)*HOP/SR:0, of_s=x.length/SR;
    if(speech_s<LEARN_MIN_S) return {print:null, speech_s, of_s};
    let n=0; for(let i=0;i<512;i++) n+=sum[i]*sum[i]; n=Math.sqrt(n);
    return {print:Array.from(sum,v=>+(v/n).toFixed(5)), speech_s, of_s};
  }finally{ busy=false; }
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
  if(hearing.prints && vpState==='idle') vpLoad();  // a first speaker learned in another window
  reflectMatch();
}
export function reflectMatch(){
  const pill=$('lpWho'), name=$('whoName'), dot=$('whoDot'), help=$('matchHelp');
  const on=matchOn(), prov=ttsProvider(), his=hearing.who&&hearing.voices?hearing.voices[prov]:null;
  if(pill){
    pill.classList.toggle('hide',!hearing.who);
    if(name) name.textContent=hearing.who||'';
    if(dot) setDot(dot,hearing.who&&on&&his?'live':'',
                   hearing.who?(on&&his?'Voiceprint match is on: the voice speaks as him'
                                :on?'No '+PROV[prov]+' voice is chosen for him: the voice picked speaks'
                                :'Voiceprint match is off: the voice picked speaks')
                              +(hearing.score!=null?' (voiceprint '+hearing.score.toFixed(2)+')':''):'');
  }
  const wrap=$('printWrap');
  if(wrap) wrap.style.display=caps.voiceprint?'':'none';
  renderTable();
  if(!help) return;
  const n=Math.max(speakers.length, hearing.prints||0);
  help.textContent=vpState==='error'?'The voiceprint model did not load (see the log).'
    :hearing.who?'Hearing '+hearing.who+(!on?'.':his?': the voice speaks as him.':': no '+PROV[prov]+' voice chosen for him.')
    :!n?'No speakers yet: capture one, or press Learn a speaker while he speaks.'
    :'Knows '+n+' speaker'+(n>1?'s':'')+'; nobody it knows is speaking.';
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
  if(!confirm('Forget '+sp.name+' and his voiceprint? Áron will not know him again until he is captured or learned again.')) return;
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
      textContent:'No speakers yet. Capture a speaker’s voice above, or press Learn a speaker while he speaks.'})));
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
    const x=el('button',{type:'button',className:'btn ico sm',textContent:'×',title:'Forget '+sp.name+' and his voiceprint'});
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
  const ready=vpLoad();
  learnCtl={};
  btn.classList.add('on'); btn.textContent='Stop';
  const recent=[];
  let clip;
  try{
    clip=await captureClip(LEARN_SECS,(t,peak,cp)=>{
      recent.push([t,cp]); while(recent.length&&recent[0][0]<t-1) recent.shift();
      const level=Math.max(...recent.map(r=>r[1]));
      say(`Listening… ${Math.max(0,LEARN_SECS-t).toFixed(0)} s left · `
          +(level<0.01?'no sound is coming in: check the input under Listen':'sound is coming in')
          +(t>=LEARN_MIN_S?' · Stop when he has said enough':''));
    },learnCtl);
  }catch(err){
    say('Microphone error: '+(err&&err.message||err)); log('warn','voiceprint Learn: '+(err&&err.message||err));
    return;
  }finally{ learnCtl=null; btn.classList.remove('on'); btn.textContent='Learn a speaker'; }
  try{
    btn.disabled=true;
    say('Making the voiceprint…');
    await ready;
    const got=await printOfClip(clip.samples,clip.rate);
    if(!got.print){ say(`Only ${Math.round(got.speech_s)} s of speech in ${Math.round(got.of_s)} s (it needs ${LEARN_MIN_S} s): learn him again while he speaks.`); return; }
    const id=await savePrint(got,'learn',{});
    if(!lists.soniox || !lists.elevenlabs) voicesChanged();
    const sp=speakers.find(x=>x.id===id), name=sp?sp.name:'';
    say(`Learned ${Math.round(got.speech_s)} s of speech, kept as ${name}. Type his name over it, and choose the voice that speaks for him.`);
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
