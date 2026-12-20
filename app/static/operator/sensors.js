// What the detectors hear in the raw microphone: a praying room (the envelope and the pitch)
// and music (YAMNet). They send readings only: the server's Mic decides.
import {diagMusic, diagPrayer} from './dom.js';
import {diagOpen, log} from './diag.js';
import {renderStageModels} from './lights.js';
import {autoMode, autoPrayer, micManual, micReading} from './mic.js';

if(window.ort&&ort.env&&ort.env.wasm){   // self-hosted ORT wasm; single-thread avoids needing COOP/COEP (SharedArrayBuffer)
  ort.env.wasm.wasmPaths='/vad/'; ort.env.wasm.numThreads=1;
  // Keep model initialization and inference off the operator and microphone event loop.
  ort.env.wasm.proxy=typeof Worker==='function';
}

// ---- prayer detector (experimental) ------------------------------------------
// Communal prayer: the whole room praying aloud at once. Soniox latches onto the
// loudest voice and writes plausible text (confidence 0.83-0.95, about what a
// sermon dips to), and YAMNet calls it plain speech, so neither can gate it. The
// SOUND gives it away, through two plain measurements of the raw audio:
//   depth  how deeply the 300-3400 Hz loudness dips between syllables (std/mean
//          of its envelope). One talker dips to near nothing between syllables;
//          fifty fill each other's gaps.
//   harm   how clean the pitch is (best normalised autocorrelation at 75-400 Hz,
//          median over 40 ms frames). One voice is periodic; a crowd is not.
// Unlike the DSP music detector this replaced (see YAMNet above), autocorrelation
// failing on many sources is the point here: it is what is being detected.
// Each feature over a 2 s window, once a second, to the server: its Mic averages them
// and decides (aron/mic.py). Calibrated on very little: hence the Experimental tag.
// validation/results/2026-11-04-prayer-gate/.
const PG_SR=16000, PG_WIN=2*PG_SR, PG_HOP=PG_SR, PG_FRAME=640, PG_ENV_DS=160;
// Quieter windows are not judged (silence, hiss). The line follows this feed's own
// level, the 90th percentile of the last 5 minutes: input gain differs from church to
// church, and this reads the raw mic, before anything Soniox does to the level.
const PG_FLOOR_DB=26, PG_TOP_N=300, PG_SILENT_RMS=0.0001;
function pgBiquad(type,f0,q){   // RBJ cookbook, at PG_SR; state kept per instance
  const w=2*Math.PI*f0/PG_SR, c=Math.cos(w), a=Math.sin(w)/(2*q), n=1+a;
  const b0=type==='lp'?(1-c)/2:(1+c)/2, b1=type==='lp'?1-c:-(1+c);
  const k={b0:b0/n,b1:b1/n,b2:b0/n,a1:-2*c/n,a2:(1-a)/n,x1:0,x2:0,y1:0,y2:0};
  return x=>{ const y=k.b0*x+k.b1*k.x1+k.b2*k.x2-k.a1*k.y1-k.a2*k.y2;
    k.x2=k.x1; k.x1=x; k.y2=k.y1; k.y1=y; return y; };
}
let pg=null;
export function pgReset(){
  const band=[pgBiquad('hp',300,0.707),pgBiquad('hp',300,0.707),pgBiquad('lp',3400,0.707),pgBiquad('lp',3400,0.707)];
  const envLp=[pgBiquad('lp',20,0.707),pgBiquad('lp',20,0.707)];
  pg={band,envLp,raw:new Float32Array(PG_WIN),rw:0,filled:0,env:new Float32Array(PG_WIN/PG_ENV_DS),ew:0,
      envN:0,acc:0,accN:0,since:0,feat:null,tops:[]};
}
pgReset();
export function pgFeed(frame,sampleRate){
  const dec=Math.max(1,Math.round(sampleRate/PG_SR));
  for(let i=0;i<frame.length;i++){
    pg.acc+=frame[i]; if(++pg.accN<dec) continue;
    const x=pg.acc/pg.accN; pg.acc=0; pg.accN=0;
    pg.raw[pg.rw]=x; pg.rw=(pg.rw+1)%PG_WIN; if(pg.filled<PG_WIN) pg.filled++;
    let y=x; for(const f of pg.band) y=f(y);
    let e=Math.abs(y); for(const f of pg.envLp) e=f(e);
    if(++pg.envN>=PG_ENV_DS){ pg.envN=0; pg.env[pg.ew]=e; pg.ew=(pg.ew+1)%pg.env.length; }
    if(++pg.since>=PG_HOP && pg.filled>=PG_WIN){ pg.since=0; pgWindow(); }
  }
}
function pgWindow(){
  const N=PG_WIN, w=new Float32Array(N);
  for(let i=0;i<N;i++) w[i]=pg.raw[(pg.rw+i)%N];
  let ss=0; for(let i=0;i<N;i++) ss+=w[i]*w[i];
  const rms=Math.sqrt(ss/N), db=20*Math.log10(rms+1e-6);
  pg.tops.push(db); while(pg.tops.length>PG_TOP_N) pg.tops.shift();
  const top=pg.tops.slice().sort((a,b)=>a-b)[Math.floor(pg.tops.length*0.9)];
  let f=null;
  if(rms>=PG_SILENT_RMS && db>=top-PG_FLOOR_DB){
    const E=pg.env, M=E.length; let m=0; for(let i=0;i<M;i++) m+=E[i]; m/=M;
    let v=0; for(let i=0;i<M;i++) v+=(E[i]-m)*(E[i]-m);
    const depth=m>0?Math.sqrt(v/M)/m:0;
    // Pitch at 8 kHz (pairs averaged): 400 Hz is far below its Nyquist, and it
    // is a quarter of the work. Frames quieter than a quarter of the window's
    // level are gaps, not voice: relative, so a quiet feed is judged like a hot one.
    const F=PG_FRAME>>1, SR8=PG_SR>>1, lo=Math.floor(SR8/400), hi=Math.floor(SR8/75);
    const hs=[], fr=new Float32Array(F);
    for(let a=0;a+PG_FRAME<=N;a+=PG_FRAME){
      let mu=0; for(let i=0;i<F;i++){ const v=(w[a+2*i]+w[a+2*i+1])/2; fr[i]=v; mu+=v; } mu/=F;
      let e0=0; for(let i=0;i<F;i++){ const v=fr[i]-mu; fr[i]=v; e0+=v*v; }
      if(e0<=0 || Math.sqrt(e0/F)<rms/4) continue;
      let best=-1;
      for(let L=lo;L<hi;L++){ let c=0; const n=F-L; for(let i=0;i<n;i++) c+=fr[i]*fr[i+L]; if(c>best) best=c; }
      hs.push(best/e0);
    }
    if(hs.length>=5){ hs.sort((a,b)=>a-b); f={depth,harm:hs[hs.length>>1]}; }
  }
  pg.feat=f;
  micReading('prayer',{depth:f&&f.depth,harm:f&&f.harm,db},performance.now());
  pgRenderDiag();
}
// ---- end of prayer detector ----
// ---- music detector (YAMNet) -----------------------------------------------
// Singing only. Prayer is not here: one person praying is ordinary speech, and a
// classifier for it would really be detecting "quieter and flatter", which is
// also how people read Scripture. COMMUNAL prayer is different (many voices at
// once) and has its own detector, the prayer detector above.
//
// This replaced a hand-rolled DSP version (autocorrelation F0 + held-note
// detection) that strobed on real worship music. The reason is worth keeping:
// autocorrelation assumes ONE periodic source, and a band plus a congregation is
// polyphonic -- the lag estimate hops between chord tones frame to frame, so the
// "held note" feature collapsed exactly where it was meant to be strongest. No
// amount of threshold tuning fixes a feature that is wrong for the signal.
//
// YAMNet is trained on AudioSet -- real, polyphonic, badly-recorded audio -- and
// does not care. It runs on the onnxruntime-web vendored in /vad, fully offline.
const YAM_SR=16000;           // YAMNet's native rate
const YAM_WIN=15600;          // its 0.96s analysis window -- exactly one frame per run
const YAM_HOP=8000;           // run every 0.5s of new audio
// Class indices, verified against app/models/yamnet_class_map.csv rather than
// taken from the model card -- which says Singing=27, while the official map says
// 27 is "Chant" and Singing is 24. Both are useful in a church; the point is that
// the numbers come from the file sitting next to the weights.
const YAM_MUSIC=[132,133,                     // Music, Musical instrument
                 24,25,27,28,29,250,          // Singing, Choir, Chant, Mantra, Child singing, A capella
                 253,254,                     // Christian music, Gospel music
                 134,135,136,137,138,141,     // guitar family, Strum
                 147,148,149,150,151,152,153, // keyboard, piano, organ, synth
                 156,157,159];                // Percussion, Drum kit, Drum
const YAM_SPEECH=[0,1,2,3,5];   // Speech, Child speech, Conversation, Narration, Speech synthesizer
// Drums, and the window's embedding (1024 numbers, YAMNet's second output), are for Gate music on
// Loose: the server judges from them whether someone is talking over the music (aron/talk.py).
const YAM_DRUMS=[156,157,158,159,160,161,162,163,166,167];  // Percussion, Drum kit, machine, Drum, Snare, Rimshot, roll, Bass drum, Cymbal, Hi-hat
// The server's Mic (aron/mic.py) votes with the share of music against speech, over a
// median of windows, and moves the Mic: the reasons for its numbers are in the page that
// decided them (validation/v2/index.html). A window where neither side clears this is no
// vote, and the diagnostics say so.
const YAM_MIN_CONF=0.05;
export let yamSession=null, yamState='idle', yamBusy=false;
let mdRing=new Float32Array(YAM_WIN), mdW=0, mdFilled=0, mdSinceRun=0;
let mdAcc=0, mdAccN=0;
let mdFeat=null;

export async function mdLoad(){
  if(yamSession || yamState==='loading') return;
  yamState='loading'; mdRenderDiag();
  try{
    yamSession=await ort.InferenceSession.create('/models/yamnet.onnx');
    yamState='ready';
    log('ok','music detector ready (YAMNet)');
    renderStageModels();          // light the chip now that it really is running
  }catch(err){
    yamState='error';
    // Non-fatal by design: with no detector the badge simply stays where the
    // operator put it, which is the safe failure -- translation keeps running.
    log('err','music detector unavailable: '+err.message+' — Gate music cannot hold the pipeline');
    renderStageModels();          // show it struck through rather than silently absent
  }
  mdRenderDiag();
}
export function mdReset(){
  mdW=0; mdFilled=0; mdSinceRun=0; mdAcc=0; mdAccN=0;
  mdFeat=null; yamHist.length=0;
  mdRenderDiag();
}
// Decimate to YAM_SR with a box filter. Crude as an anti-alias, but YAMNet reads
// a 64-band log-mel spectrogram -- far coarser than the artefacts this leaves.
export function mdFeed(frame,sampleRate){
  if(yamState==='error') return;
  const dec=Math.max(1,Math.round(sampleRate/YAM_SR));
  for(let i=0;i<frame.length;i++){
    mdAcc+=frame[i]; mdAccN++;
    if(mdAccN>=dec){
      mdRing[mdW]=mdAcc/mdAccN; mdW=(mdW+1)%YAM_WIN; mdAcc=0; mdAccN=0;
      if(mdFilled<YAM_WIN) mdFilled++;
      if(++mdSinceRun>=YAM_HOP && mdFilled>=YAM_WIN){ mdSinceRun=0; mdRun(); }
    }
  }
}
// The music, speech and drum classes of a run: the most any frame gave each.
function yamClasses(out){
  const o=out[yamSession.outputNames[0]], d=o.data, nFr=o.dims[0], nCls=o.dims[1];
  let m=0, s=0, dr=0;
  for(let f=0;f<nFr;f++){
    const base=f*nCls;
    for(const c of YAM_MUSIC){ const v=d[base+c]; if(v>m) m=v; }
    for(const c of YAM_SPEECH){ const v=d[base+c]; if(v>s) s=v; }
    for(const c of YAM_DRUMS){ const v=d[base+c]; if(v>dr) dr=v; }
  }
  return {music:m, speech:s, drums:dr};
}
// The run's embedding, its frames' mean, packed for the link: one byte a number, each
// round(v / top * 255) (YAMNet's are never below 0), base64, and top. Null without one.
export function yamEmbedding(out){
  const name=Object.keys(out).find(n=>out[n] && out[n].dims && out[n].dims[1]===1024);
  if(!name) return null;
  const o=out[name], d=o.data, nFr=o.dims[0], e=new Float32Array(1024);
  for(let f=0;f<nFr;f++) for(let i=0;i<1024;i++) e[i]+=d[f*1024+i]/nFr;
  let top=0;
  for(const v of e) if(v>top) top=v;
  let bin='';
  for(const v of e) bin+=String.fromCharCode(top>0?Math.round(Math.max(0,v)/top*255):0);
  return {emb:btoa(bin), top};
}
// What YAMNet heard of the last `ms` (its runs every half second), for the voiceprint
// (speaker.js): the mean of their music and speech, or null without runs.
const YAM_HIST_MS=10000;
export const yamHist=[];
export function yamOver(ms){
  const since=performance.now()-ms, h=yamHist.filter(x=>x.at>=since);
  if(yamState!=='ready' || !h.length) return null;
  return {music:h.reduce((a,x)=>a+x.music,0)/h.length, speech:h.reduce((a,x)=>a+x.speech,0)/h.length};
}
// YAMNet over a clip at 16 kHz (a capture, a Learn): [{at (its first sample), music, speech}] for
// a frame every half second. Between the live runs, never beside one.
export async function yamScores(x){
  const out=[];
  if(!yamSession) return out;
  for(let a=0;a+YAM_WIN<=x.length;a+=YAM_HOP){
    while(yamBusy) await new Promise(r=>setTimeout(r,20));
    yamBusy=true;
    try{
      const feeds={}; feeds[yamSession.inputNames[0]]=new ort.Tensor('float32',x.slice(a,a+YAM_WIN),[YAM_WIN]);
      out.push({at:a, ...yamClasses(await yamSession.run(feeds))});
    }finally{ yamBusy=false; }
  }
  return out;
}
function mdSnapshot(){
  const out=new Float32Array(YAM_WIN);
  for(let i=0;i<YAM_WIN;i++) out[i]=mdRing[(mdW+i)%YAM_WIN];
  return out;
}
// Inference is async and must never queue up: a run still in flight means the
// machine is already at its limit, and the right response is to skip this hop
// rather than build a backlog of stale windows behind it.
async function mdRun(){
  if(!yamSession || yamBusy) return;
  yamBusy=true;
  try{
    const wav=mdSnapshot();
    const feeds={}; feeds[yamSession.inputNames[0]]=new ort.Tensor('float32',wav,[wav.length]);
    const t0=performance.now();
    const out=await yamSession.run(feeds);
    const ms=performance.now()-t0;
    const {music:m, speech:s, drums}=yamClasses(out);
    const informative=Math.max(m,s)>=YAM_MIN_CONF;
    mdFeat={music:m,speech:s,drums,raw:informative?m/(m+s):null,ms,informative};
    const now=performance.now();
    yamHist.push({at:now, music:m, speech:s});
    while(yamHist.length && yamHist[0].at<now-YAM_HIST_MS) yamHist.shift();
    micReading('music',{music:m,speech:s,drums,...(yamEmbedding(out)||{})},now);
    mdRenderDiag();
  }catch(err){
    log('warn','music detector run failed: '+err.message);
  }finally{ yamBusy=false; }
}
export function pgRenderDiag(){
  if(!diagOpen) return;
  const f=x=>x==null?' —  ':x.toFixed(2);
  diagPrayer.textContent='prayer detector  depth '+f(pg.feat&&pg.feat.depth)+'  pitch '+f(pg.feat&&pg.feat.harm)
    +(pg.feat?'':'  (too quiet to judge)')+'   '+(!autoPrayer?'gate off':micManual?'MANUAL':'AUTO')+'\n'
    +'  one voice ~1.1 / 0.7; a praying room ~0.3 / 0.4 (the server judges them: aron/mic.py)';
}
export function mdRenderDiag(){
  if(!diagOpen) return;
  if(yamState!=='ready'){
    diagMusic.textContent='music detector  ('
      +(yamState==='error' ? 'UNAVAILABLE — see log' : yamState)+')';
    return;
  }
  if(!mdFeat){ diagMusic.textContent='music detector  (ready — waiting for audio)'; return; }
  const p=x=>String(Math.round(x*100)).padStart(3)+'%';
  diagMusic.textContent='music detector  YAMNet music '+p(mdFeat.music)+'  speech '+p(mdFeat.speech)+'  drums '+p(mdFeat.drums)
    +'  this window '+(mdFeat.informative?p(mdFeat.raw):' — (too quiet to judge)')
    +'   '+mdFeat.ms.toFixed(0)+'ms/run   '+(!autoMode?'gate off':micManual?'MANUAL':'AUTO');
}
