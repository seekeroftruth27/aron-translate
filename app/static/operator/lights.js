// The header's chips: one for each service whose key is in use, with a light for how it is doing. What a key does here
// comes with the settings (plan.keys, aron/service.py); what asks only now and then (the Attendant, the voice's shorter
// lines) is there once it has asked (scripts/costs.py used). Pointed at, a chip says what it does and how long it takes.
import {modelSel, ttsProv} from './dom.js';
import {routerSlow} from './latency.js';
import {caps} from './caps.js';
import {issues} from './health.js';
import {renderLanes} from './lanes.js';
import {listening, sxModel} from './listen.js';
import {renderPlaces} from './places.js';
import {earLabels, plan, selectedEars} from './settings.js';
import {engHere} from './transcript.js';

export function nativeMode(){ return !!plan.native; }
export function routerOn(){ return !!plan.router; }
export function sonioxWritesAll(){ return plan.all_native ?? nativeMode(); }
export function voiceLabel(){ return ttsProv.selectedOptions[0]?.textContent||'Voice'; }

// What a key is for: its name, what does it, and its trouble's name on the health light.
const PARTS={
  stt:{name:'Speech-to-text', does:()=>sxModel(), ill:/^stream/},
  ear:{name:'Extra ears', does:key=>selectedEars().filter(n=>n.split('-')[0]===key).map(n=>earLabels[n]||n).join(', ')},
  router:{name:'Decision Router', does:()=>caps.router_model, ill:/^router$/},
  llm:{name:'Translator', does:()=>modelSel.value+(plan.hears_audio?' + audio':''), ill:/^translator(\.|$)/},
  tts:{name:'Voice', does:voiceLabel, ill:/^voice$/},
};
// ...and what is paid for beside them, by its line in the costs.
const ASIDE={Backup:'lines the model was late with', Punctuation:'full stops between captions', Quotations:'quotation marks', 'Voice shortener':'keeping the voice on time',
             'Voice director':'expression tags', Verses:'the Attendant', 'Verses gate':'the Attendant'};
const RANK=['','live','held','fallback','reconnecting','error'];
const worse=(a,b)=>RANK.indexOf(b[0])>RANK.indexOf(a[0]) ? b : a;
const WAITING=3;                                     // captions waiting for the translator: it is behind (aron/pipeline/pump.py)

const light={}, stats={};                            // by part: [its state, what is wrong]; its averages (latency.js)
let called={};                                       // by key: the lines it was paid for in the last few minutes
export function setLight(part,state,text){
  if(state||text) light[part]=[state||'',text||'']; else delete light[part];
  renderServices();
}
export function setStats(s){ Object.assign(stats,s); renderServices(); }
export function takeCalled(v){ called=v||{}; renderServices(); }

// A pinned model that has changed, or one far slower than when it was measured (as the page opened).
function oddity(part){
  const model=part==='llm' ? modelSel.value : part==='router' ? caps.router_model : '';
  const pin=(caps.model_pins||[]).find(p=>p.model===model), slow=(caps.model_slow||[]).find(s=>s.model===model);
  return pin ? model+' '+pin.status+(pin.detail?': '+pin.detail:'')
    : slow ? model+' is slow: '+slow.p50+' s for a caption, measured at '+slow.baseline+' s' : '';
}
/** How a part is doing: [state, what is wrong]. */
function how(part){
  const {ill}=PARTS[part], odd=oddity(part), wrong=ill && issues().find(i=>ill.test(i.key));
  let now=light[part]||['',''];
  if(part==='router' && listening) now=routerSlow() ? ['held','often too late'] : ['live',''];
  if(odd) now=worse(now,['held',odd]);
  return wrong ? worse(now,[wrong.level==='error'?'error':'held',wrong.text]) : now;
}
const chips=[...document.querySelectorAll('.lights .pill')];
export function renderServices(){
  const keys=plan.keys||{}, on=listening||!!engHere?.listening;
  for(const chip of chips){
    const key=chip.dataset.service, parts=keys[key]||[];
    const aside=[...new Set((on&&called[key]||[]).map(line=>ASIDE[line]).filter(Boolean))];
    chip.classList.toggle('hide',!parts.length && !aside.length);
    const each=parts.map(p=>[p,how(p)]), [dot,late]=[chip.querySelector('.dot'),chip.querySelector('.lq')];
    let [state]=each.reduce((a,[,b])=>worse(a,b),['','']);
    if(!state && called[key] && !parts.some(p=>p in light)) state='live';       // an ear, another window's service: that it is paid for says that it works
    if(state==='live' && !on) state='';                                         // a call that was out at Stop has answered since
    const cls=('dot '+state).trim();
    if(dot.className!==cls) dot.className=cls;
    const waiting=parts.includes('llm')&&engHere?.waiting||0, text=waiting>=WAITING ? waiting+' waiting' : '';
    if(late.textContent!==text) late.textContent=text;
    const title=[...each.map(([p,[s,why]])=>[PARTS[p].name+': '+PARTS[p].does(key), s!=='live'&&why, stats[p]].filter(Boolean).join(' · ')),
                 aside.length ? (parts.length?'Also: ':'Used for: ')+aside.join(', ') : ''].filter(Boolean).join('\n');
    if(chip.title!==title) chip.title=title;
  }
}

// ---- the outputs, as the server last said (status.outputs) -----------------------------
export let pipe={projectors:0,screens:{},web:null};
export function takePipe(p){
  const says=x=>JSON.stringify([x.screens,x.web?.ok]), moved=says(pipe)!==says(p);
  pipe=p;
  if(moved){ renderLanes(); renderPlaces(); }           // a tag says whether its language gets there
}
