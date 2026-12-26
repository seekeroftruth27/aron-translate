// Where each language goes: the tables in Settings (Projector, a projector a row; Online and Voice, a language a
// row), and for its tag beside the transcript whether anybody there has it (lanes.js). The server resolves them (aron/service.py):
// it gives a language that joins the service its place beside another, and one that comes back the place it had.
import {$, ttsBox} from './dom.js';
import {log} from './diag.js';
import {caps, LANG_NAMES, listed} from './caps.js';
import {askNames, idOf, named, outputOf, outputs, usual} from './devices.js';
import {clearLocal, localIssue} from './health.js';
import {ICON, renderLanes} from './lanes.js';
import {langs, voiceCan} from './languages.js';
import {pipe} from './lights.js';
import {SINK_OK, sinkWhy, testOutput} from './player.js';
import {forgetOldOutput, menu, plan, saveSettings} from './settings.js';
import {engHere} from './transcript.js';

const nameOf=c=>LANG_NAMES[c]||c;
const AT_ONCE=2;                                  // languages that take turns on a projector, or on an output (aron/settings.py)
// The settings, as the operator has them. They may name languages that are not in the service now.
//   projectors  {window: languages}, "0" the window at Áron's own port, "pp" ProPresenter's Message
//   speakers    {language: the output's name, '' for this computer's own choice}
//   webText, webSpeech   the languages the website has, to read and to hear
//   webAsked    those that are here because a phone asked (aron/asks.py): the server's alone to change
export let projectors={0:['en']}, speakers={en:''}, webText=[], webSpeech=[], webAsked=[];
/** A change made in another window, or by the server. */
export function takePlaces(key,v){
  if(!v || typeof v!=='object') return;
  if(key==='projectors') projectors=v; else if(key==='speakers') speakers=v;
  else if(key==='webText') webText=v; else if(key==='webSpeech') webSpeech=v; else if(key==='webAsked') webAsked=v;
  renderLanes(); renderPlaces();
}
function changed(what){
  log('info',what);
  renderLanes(); renderPlaces();
  saveSettings();
}

// ---- the projector windows ------------------------------------------------------------------
export const windows=()=>Object.keys(projectors).filter(k=>k!=='pp').sort();
export const portOf=k=>(caps.port||+location.port||80)+ +k;
const here=k=>langs.filter(c=>projectors[k]?.includes(c));
const openAt=k=>pipe.screens?.[k]||0;
const ppHere=()=>!!caps.propresenter && !caps.propresenter_follow_mic;
/** The caption strip is a page of its own (app/projector.html): drag its window to the big screen and fill it with
 *  F11. ProPresenter, or another computer (CT_LAN=1), can open the same address. */
export function openProjector(k){
  window.open(k==='0' ? '/projector' : location.protocol+'//'+location.hostname+':'+portOf(k)+'/',
              'aronProjector'+(k==='0'?'':k),'width=1280,height=400');
}
const called=k=>k==='pp' ? 'ProPresenter' : 'projector '+portOf(k);
let adding='';                                    // the projector whose + is open
function show(k,code,on){
  projectors={...projectors,[k]:(projectors[k]||[]).filter(c=>c!==code).concat(on?code:[])}; adding='';
  changed(nameOf(code)+(on?' on ':' off ')+called(k));
  if(!on) back('+'+k);
}
/** What was pressed is gone from the table: the keyboard goes on from here. */
const back=at=>$('wallTable').querySelector('[data-at="'+at+'"]')?.focus({preventScroll:true});
const free=()=>[1,2,3,4,5,6,7,8].map(String).find(n=>!(n in projectors));
function addWindow(e){
  e.stopPropagation();
  // It starts with a language that no projector has yet, or asks for one.
  const k=free(), one=langs.filter(c=>!windows().some(w=>projectors[w].includes(c))).slice(0,1);
  projectors={...projectors,[k]:one}; adding=one.length ? '' : k;
  changed(called(k)+' added');
}
function dropWindow(k){
  const {[k]:gone,...rest}=projectors;
  projectors=rest;
  changed(called(k)+' removed'); back('port+');
}

// ---- the website and the outputs ---------------------------------------------------------------
export function laneOut(){ return plan.out||{text:[],speech:[]}; }
export function webOn(){ return !!plan.out?.web; }
function web(code,what,on){
  const with_=(list,yes)=>yes ? list.includes(code)?list:list.concat(code) : list.filter(c=>c!==code);
  if(what==='speech'){ webSpeech=with_(webSpeech,on); if(on) webText=with_(webText,true); }      // a phone hears what it reads
  else webText=with_(webText,on);
  changed(nameOf(code)+': '+(what==='speech'?'speech':'text')+' online '+(on?'ON':'OFF'));
}
// The computer's own choice, and that same device by its name, are one output: two languages take turns on it.
const deviceOf=name=>idOf(name||usual)||name;
function speakOn(code,name){
  const next={...speakers}; delete next[code];
  if(name!=null){
    const twin=langs.find(c=>next[c]!=null && deviceOf(next[c])===deviceOf(name));
    next[code]=twin ? next[twin] : name;
  }
  speakers=next; forgetOldOutput();
  changed(nameOf(code)+': '+(name==null?'no voice in the room':'voice on '+(name||'this computer’s own output')));
}

// ---- where a language goes now -------------------------------------------------------------------
const tube=code=>!!caps.youtube && (!caps.youtube_lang || caps.youtube_lang.split('-')[0].toLowerCase()===code.split('-')[0]);
/** For its tag: each place is 'on' while it has the language, 'set' where it is meant to and does not (its window is
 *  not open, its output not plugged in), or ''. `goes` is the same in words. `vain`: why nobody has it, although it
 *  is translated or spoken, and paid for. */
export function where(code){
  const {screens={},speakers:outs={}}=plan.room||{}, out=laneOut(), on=!!engHere?.listening;
  const mine=Object.keys(screens).filter(k=>screens[k].includes(code)), up=mine.filter(k=>k==='pp' || openAt(k)), own=openAt(code);
  const screen=up.length || own ? 'on' : mine.length ? 'set' : '';
  const text=out.text.includes(code), speech=out.speech.includes(code), phone=!text ? '' : pipe.web && !pipe.web.ok ? 'set' : 'on';
  const name=outs[code], able=!!caps.tts && voiceCan(code), talks=able && ttsBox.checked, away=!!name && SINK_OK && named && idOf(name)===null;
  const speaker=name==null ? '' : talks && !away ? 'on' : 'set';
  const goes=[...mine.map(k=>k==='pp' ? 'ProPresenter' : 'projector '+portOf(k)+(openAt(k)?'':' (not open)')), own ? 'a screen of its own' : '',
    text ? 'phones, '+(speech?'text and speech':'text') : '', tube(code) ? 'YouTube' : '',
    name==null ? '' : 'voice on '+(name||usual||'this computer')+(away?' (not plugged in)':!able?' (the chosen voice can’t speak it)':talks?'':' (off)')].filter(Boolean);
  const why=[mine.length && !up.length ? 'no window is open at '+listed(mine.map(portOf)) : '', phone==='set' ? 'the website does not answer' : '',
    speaker==='set' ? (away?'its output is not plugged in':able?'Speak is off':'the chosen voice can’t speak it') : ''].filter(Boolean);
  const has=screen==='on' || phone==='on' || speaker==='on' || tube(code);
  const vain=!goes.length ? 'It goes nowhere: give it a projector, phones or an output'
    : !on ? '' : !has ? 'Nobody gets it: '+listed(why)
    : talks && away && !(speech && phone==='on') ? 'Its voice is made for nobody: its output is not plugged in' : '';
  return {screen, phone, speaker, goes:goes.join(' · ')||'nowhere', vain};
}

// ---- the tables ------------------------------------------------------------------------------------
const el=(tag,cls='',text='')=>{ const e=document.createElement(tag); if(cls) e.className=cls; if(text) e.textContent=text; return e; };
const button=(cls,html,title,act,at)=>{
  const b=el('button',cls); b.type='button'; b.innerHTML=html; b.title=title; b.setAttribute('aria-label',title); b.addEventListener('click',act);
  if(at) b.setAttribute('data-at',at);            // what it is for: draw() finds it again by this
  return b;
};
const drawn=new Map();
/** A table is made again only where it says something else: an open menu stays open, and the keyboard where it was.
 *  A row: what names it, then its cells. */
function draw(id,says,head,rows){
  const box=$(id), key=JSON.stringify([langs.map(nameOf),says]);
  if(drawn.get(id)===key) return;
  drawn.set(id,key);
  const at=box.contains(document.activeElement) ? document.activeElement.dataset.at : '';
  const cell=(tag,what,scope)=>{ const c=el(tag); if(scope) c.setAttribute('scope',scope); c.append(...[what].flat()); return c; };
  const line=(...cells)=>{ const tr=el('tr'); tr.append(...cells); return tr; };
  const thead=el('thead'), body=el('tbody');
  thead.append(line(...head.map(h=>cell('th',h,'col'))));
  body.append(...rows().map(([name,...cells])=>line(cell('th',name,'row'),...cells.map(c=>cell('td',c)))));
  box.replaceChildren(thead,body);
  if(at) [...box.querySelectorAll('[data-at]')].find(x=>x.dataset.at===at)?.focus({preventScroll:true});
}
const rowName=code=>webAsked.includes(code) ? [nameOf(code),el('small','','asked for by a phone')] : nameOf(code);
/** A projector a row: its port, which opens it; its languages, each with an ×; + for another; and a bin. */
function drawProjectors(){
  const ks=windows(), all=ppHere() ? [...ks,'pp'] : ks, more=ks.length<(menu.windows||1);
  const others=k=>here(k).length<AT_ONCE ? langs.filter(c=>!here(k).includes(c)) : [];
  if(!all.includes(adding) || !others(adding).length) adding='';
  const port=k=>{
    if(k==='pp') return el('span','port','ProPresenter');
    const n=openAt(k);
    return button('port',portOf(k)+(n ? '<span class="dot live"></span>' : ICON.open),
      (n?'Open now. ':'')+'Open projector '+portOf(k)+' in a window (F11 fills the screen)',()=>openProjector(k),'port'+k);
  };
  const tag=(k,code)=>{
    const t=el('span','lang',code.toUpperCase()); t.title=nameOf(code);
    t.append(button('',ICON.x,'Take '+nameOf(code)+' off '+called(k),()=>show(k,code,false),code+k));
    return t;
  };
  const add=k=>{
    const box=el('div','dlwrap'), b=button('lang add',ICON.plus,'Add a language to '+called(k),e=>{ e.stopPropagation(); adding=adding===k ? '' : k; drawProjectors(); },'+'+k);
    b.setAttribute('aria-haspopup','true'); b.setAttribute('aria-expanded',adding===k?'true':'false');
    box.append(b);
    if(adding===k){
      const m=el('div','menu'); m.setAttribute('role','menu');
      m.append(...others(k).map(code=>{
        const o=button('opt','',nameOf(code)+' on '+called(k),()=>show(k,code,true),code+k);
        o.setAttribute('role','menuitem'); o.append(nameOf(code),el('span','k',code.toUpperCase()));
        return o;
      }));
      box.append(m);
    }
    return box;
  };
  const set=k=>{ const box=el('div','set'); box.append(...here(k).map(c=>tag(k,c)),...(others(k).length ? [add(k)] : [])); return box; };
  draw('wallTable',[all.map(k=>[k,here(k),openAt(k)]),caps.port,more,adding],['Port','Languages',''],()=>[
    ...all.map(k=>[port(k), set(k),
      k==='0' || k==='pp' ? '' : button('btn ico sm bin',ICON.bin,'Remove '+called(k),()=>dropWindow(k))]),
    ...(more ? [[button('port add',ICON.plus+portOf(free()),'Add a projector at port '+portOf(free()),addWindow,'port+'),'','']] : [])]);
  const host=(caps.lan_url||'').replace(/^https?:\/\//,'').replace(/:\d+$/,'');
  $('wallHelp').textContent=all.some(k=>here(k).length>1) ? 'Two take turns: the one not being spoken shows' : '';
  $('wallWhere').textContent=host ? 'On other computers: '+ks.map(k=>host+':'+portOf(k)).join(', ') : 'Other computers need CT_LAN=1 in .env';
}
document.addEventListener('click',e=>{ if(adding && !e.target.closest?.('.menu')){ adding=''; drawProjectors(); } });
document.addEventListener('keydown',e=>{                                 // Esc closes the menu, and not Settings with it: so before them
  if(e.key!=='Escape' || !adding) return;
  const k=adding; e.stopPropagation(); adding=''; drawProjectors(); back('+'+k);
},true);
function drawOnline(){
  const out=laneOut(), sw=(code,what,on,no)=>{
    const b=el('input','sw'); b.type='checkbox'; b.checked=on; b.disabled=!!no; b.setAttribute('data-at',code+what);
    b.title=no||''; b.setAttribute('aria-label',nameOf(code)+' '+what);
    b.addEventListener('change',()=>web(code,what,b.checked));
    return b;
  };
  const text=c=>webText.includes(c), mute=c=>!caps.tts?'Needs an ElevenLabs or Soniox key':!voiceCan(c)?'The chosen voice can’t speak '+nameOf(c):'';
  $('webTable').classList.toggle('hide',!caps.publish); $('noWeb').classList.toggle('hide',!!caps.publish);
  if(caps.publish) draw('webTable',langs.map(c=>[text(c),webSpeech.includes(c),mute(c),webAsked.includes(c)]),['','Text','Speech'],
    ()=>langs.map(c=>[rowName(c),sw(c,'text',text(c)),sw(c,'speech',text(c) && webSpeech.includes(c) && !mute(c),mute(c))]));
}
function drawOutputs(){
  const on=c=>speakers[c]!=null;
  const pick=code=>{
    const s=el('select'), now=speakers[code], it=now ? outputOf(now) : null, mute=!voiceCan(code);
    const others=name=>langs.filter(c=>c!==code && on(c) && deviceOf(speakers[c])===deviceOf(name)).length;
    const add=(text,value,name)=>{ const o=el('option','',text); o.value=value; o.disabled=name!=null && others(name)>=AT_ONCE; s.append(o); };
    s.setAttribute('data-at',code); s.setAttribute('aria-label','Output for '+nameOf(code));
    add('None','-'); add(usual?'Default: '+usual:'Default','=','');
    for(const o of outputs) add(o.name,'='+o.name,o.name);
    if(now && !it) add((named?'Not plugged in: ':'')+now,'='+now,now);
    s.value=!on(code) || mute ? '-' : '='+(it?it.name:now);
    s.disabled=mute || !SINK_OK && !on(code) && !!outputs.length; s.title=mute ? 'The chosen voice can’t speak '+nameOf(code) : '';
    s.addEventListener('change',()=>speakOn(code,s.value==='-' ? null : s.value.slice(1)));
    for(const e of ['mousedown','keydown']) s.addEventListener(e,ev=>askNames(ev,why=>log('warn',why)));
    const test=button('btn ico sm',ICON.play,'Play two notes there',()=>testOutput(now).catch(e=>log('warn','the test sound: '+e.message)));
    test.disabled=!on(code) || !!now && !it;
    const both=el('div','pick'); both.append(s,test);
    return both;
  };
  draw('outTable',[langs.map(c=>[speakers[c],voiceCan(c),webAsked.includes(c)]),outputs,usual,named],['','Output'],()=>langs.map(c=>[rowName(c),pick(c)]));
  $('outHelp').textContent=!SINK_OK ? sinkWhy : langs.filter(on).some((c,i,all)=>all.slice(0,i).some(d=>speakers[d]===speakers[c])) ? 'Two take turns: the one not being spoken is heard' : '';
  // The default is another device than it was, or a device is known by another name: two voices at once from one loudspeaker.
  const two=langs.filter(on).flatMap((c,i,all)=>all.slice(0,i).filter(d=>speakers[d]!==speakers[c] && deviceOf(speakers[d])===deviceOf(speakers[c])).map(d=>[d,c]))[0];
  if(two && ttsBox.checked) localIssue('voice.same','warn',listed(two.map(nameOf))+' are spoken over each other: both are on '+(usual||'one output'),'Pick the same line for both in Settings › Voice, and they take turns. Or give one of them another output.');
  else clearLocal('voice.same');
}
export function renderPlaces(){ if(langs.length){ drawProjectors(); drawOnline(); drawOutputs(); } }

// ---- the Project button: the window, or which one -------------------------------------------------------
const projBtn=$('project'), projMenu=$('projMenu');
const openMenu=on=>{ projMenu.hidden=!on; projBtn.setAttribute('aria-expanded',on?'true':'false'); };
projBtn.addEventListener('click',()=>{
  const ks=windows();
  if(ks.length<2) return openProjector(ks[0]||'0');
  projMenu.replaceChildren(...ks.map(k=>{
    const b=button('opt','<span class="dot'+(openAt(k)?' live':'')+'"></span>'+portOf(k)+'<span class="k"></span>','Open projector '+portOf(k),()=>{ openMenu(false); openProjector(k); });
    b.setAttribute('role','menuitem'); b.lastChild.textContent=listed(here(k).map(nameOf))||'no language';
    return b;
  }));
  openMenu(projMenu.hidden);
});
document.addEventListener('click',e=>{ if(!projMenu.hidden && !projMenu.contains(e.target) && !projBtn.contains(e.target)) openMenu(false); });
document.addEventListener('keydown',e=>{ if(e.key==='Escape' && !projMenu.hidden){ openMenu(false); projBtn.focus(); } });
