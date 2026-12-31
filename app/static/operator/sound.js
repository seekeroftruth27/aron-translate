// What the server's detectors hear in this page's microphone (the status part "sound",
// aron/sound.py), for the input's tip and the diagnostics. What it means is the Mic's to say.
import {diagMusic, diagPrayer} from './dom.js';
import {diagOpen} from './diag.js';
import {autoMode, autoPrayer, micManual, renderInput} from './mic.js';

export let sound={music:'loading', heard:{}, ms:null};
export function takeSound(v){
  const was=sound.music;
  sound=v;
  if(sound.music!==was) renderInput();
  renderSound();
}
export function renderSound(){
  if(!diagOpen) return;
  const {music:m, prayer:p}=sound.heard, gate=on=>'   '+(!on?'gate off':micManual?'MANUAL':'AUTO');
  const n=x=>x==null?' —  ':x.toFixed(2), pct=x=>String(Math.round(x*100)).padStart(3)+'%';
  diagMusic.textContent='music detector  '+
    (sound.music!=='ready'?'('+(sound.music==='error'?'UNAVAILABLE: see the server’s window':sound.music)+')'
     :!m?'(ready, waiting for audio)'
     :'YAMNet music '+pct(m.music)+'  speech '+pct(m.speech)+'  drums '+pct(m.drums)+'  this window '
      +(Math.max(m.music,m.speech)>=0.05?pct(m.music/(m.music+m.speech)):' — (too quiet to judge)')+'   '+sound.ms+' ms a run'+gate(autoMode));
  diagPrayer.textContent='prayer detector  depth '+n(p&&p.depth)+'  pitch '+n(p&&p.harm)+'  voices '+(p&&p.voices!=null?pct(p.voices):' — ')
    +(p&&p.depth==null?'  (no sound)':'')+gate(autoPrayer)+'\n'
    +'  one voice ~1.1 / 0.7; a praying room ~0.3 / 0.4, with voices in it (the server judges them: aron/mic.py)';
}
