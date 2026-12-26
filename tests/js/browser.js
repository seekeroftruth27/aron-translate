// A stand-in for the browser, for the operator page's modules in node: the page's own markup
// (app/index.html) as a little DOM, a clock the test moves, and sockets, fetches and audio the
// test answers. Import it before any of the page's modules: they find their controls as they load.
//
//   import {B, tick, settle} from './browser.js';
//   const listen = await import('../../app/static/operator/listen.js');
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

export const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const OPERATOR = path.join(ROOT, 'app', 'static', 'operator');

// ---- the clock: performance.now() is time since the page opened, and timers wait for tick()
export const B = {
  t: 0, epoch: 1_800_000_000_000, timers: [], tid: 0,
  sockets: [], fetches: [], answer: null, storage: {}, session: {}, opened: [],
};
function addTimer(fn, ms, every){ const id=++B.tid; B.timers.push({id, at:B.t+Math.max(0,+ms||0), fn, every, n:id}); return id; }
function dropTimer(id){ B.timers=B.timers.filter(t=>t.id!==id); }
/** Moves the clock `ms` on, running each timer that falls due, in order. */
export function tick(ms=0){
  const end=B.t+ms;
  for(;;){
    B.timers.sort((a,b)=>a.at-b.at||a.n-b.n);
    const t=B.timers[0];
    if(!t || t.at>end) break;
    B.t=Math.max(B.t,t.at);
    if(t.every!=null){ t.at=B.t+Math.max(1,t.every); t.n=++B.tid; } else B.timers.shift();
    t.fn();
  }
  B.t=end;
}
/** Lets what the page awaits come in: promises, then their promises. */
export async function settle(n=10){ for(let i=0;i<n;i++) await new Promise(r=>setImmediate(r)); }

globalThis.setTimeout=(fn,ms)=>addTimer(fn,ms);
globalThis.setInterval=(fn,ms)=>addTimer(fn,ms,ms);
globalThis.clearTimeout=globalThis.clearInterval=id=>dropTimer(id);
globalThis.requestAnimationFrame=fn=>addTimer(()=>fn(B.t),16);
globalThis.cancelAnimationFrame=id=>dropTimer(id);
Object.defineProperty(globalThis,'performance',{configurable:true,writable:true,
  value:{now:()=>B.t, get timeOrigin(){ return B.epoch; }}});
Date.now=()=>B.epoch+B.t;

// ---- events
class Ev{
  constructor(type,o={}){ Object.assign(this,o); this.type=type; this.bubbles=!!o.bubbles; this.defaultPrevented=false; this._stop=false; }
  preventDefault(){ this.defaultPrevented=true; }
  stopPropagation(){ this._stop=true; }
  stopImmediatePropagation(){ this._stop=true; }
}
globalThis.Event=Ev;
globalThis.KeyboardEvent=class extends Ev{};
globalThis.MouseEvent=class extends Ev{};
function listen(on,type,fn,o){ (on[type]=on[type]||[]).push({fn,capture:o===true||!!(o&&o.capture)}); }
function unlisten(on,type,fn){ if(on[type]) on[type]=on[type].filter(l=>l.fn!==fn); }
function fire(node,ev,capture){
  for(const l of [...(node._on[ev.type]||[])]){ if(l.capture!==capture && node!==ev.target) continue; ev.currentTarget=node; l.fn.call(node,ev); }
}
function dispatch(target,ev){
  ev.target=target;
  const up=[]; for(let n=target.parentNode;n;n=n.parentNode) up.push(n);
  for(const n of [...up].reverse()){ fire(n,ev,true); if(ev._stop) return !ev.defaultPrevented; }
  fire(target,ev,false);
  if(ev.bubbles) for(const n of up){ if(ev._stop) break; fire(n,ev,false); }
  return !ev.defaultPrevented;
}

// ---- elements
const VOID=new Set(['area','base','br','col','embed','hr','img','input','link','meta','source','track','wbr']);
const RAW=new Set(['style','script','textarea','title']);
const camel=s=>s.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());
const ENT={amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",nbsp:' ',middot:'·',hellip:'…',mdash:'—',ndash:'–',rsquo:'’',lsquo:'‘',
           rdquo:'”',ldquo:'“',times:'×',rarr:'→',larr:'←',harr:'↔',copy:'©',bull:'•',deg:'°',thinsp:' '};
const unent=s=>s.replace(/&(#x[0-9a-f]+|#\d+|\w+);/gi,(m,e)=>e[0]==='#'?String.fromCodePoint(e[1]==='x'||e[1]==='X'?parseInt(e.slice(2),16):+e.slice(1)):(ENT[e]??m));

class Text{
  constructor(t){ this.nodeType=3; this.nodeValue=String(t); this.parentNode=null; }
  get textContent(){ return this.nodeValue; }
  set textContent(t){ this.nodeValue=String(t); }
  remove(i){                                     // select.remove(i) takes out its option i
    if(this.localName==='select' && i!==undefined){ const o=this.options[i]; if(o) o.remove(); return; }
    if(this.parentNode) this.parentNode.removeChild(this);
  }
}
class ClassList{
  constructor(el){ this.el=el; }
  get _l(){ return this.el.className.split(/\s+/).filter(Boolean); }
  _set(l){ this.el.className=l.join(' '); }
  contains(c){ return this._l.includes(c); }
  add(...cs){ const l=this._l; for(const c of cs) if(!l.includes(c)) l.push(c); this._set(l); }
  remove(...cs){ this._set(this._l.filter(c=>!cs.includes(c))); }
  toggle(c,force){ const on=force===undefined?!this.contains(c):!!force; on?this.add(c):this.remove(c); return on; }
  replace(a,b){ if(!this.contains(a)) return false; this._set(this._l.map(c=>c===a?b:c)); return true; }
}
export class Elem{
  constructor(tag,attrs={}){
    this.nodeType=1; this.tagName=tag.toUpperCase(); this.localName=tag; this.childNodes=[]; this.parentNode=null;
    this.attributes={}; this.className=''; this.dataset={}; this._on={}; this.scrollTop=0; this._value=null;
    this.style=new Proxy({setProperty(k,v){ this[k]=v; }, removeProperty(k){ delete this[k]; }, getPropertyValue(k){ return this[k]||''; }},
                         {get:(s,k)=>k in s?s[k]:'', set:(s,k,v)=>{ s[k]=v; return true; }});
    this.classList=new ClassList(this);
    for(const [k,v] of Object.entries(attrs)) this.setAttribute(k,v);
    if(tag==='input') this.checked=attrs.checked!=null;
    if(tag==='option') this.selected=attrs.selected!=null;
  }
  // attributes, and the properties that mirror them
  setAttribute(k,v){
    v=String(v); this.attributes[k]=v;
    if(k==='class') this.className=v;
    else if(k==='id') this.id=v;
    else if(k.startsWith('data-')) this.dataset[camel(k.slice(5))]=v;
    else if(k==='value') this._value=v;
    else if(['hidden','disabled','multiple'].includes(k)) this[k]=true;
    else if(['title','type','name','min','max','step','role','placeholder','href','src'].includes(k)) this[k]=v;
  }
  getAttribute(k){ return k==='class'?this.className:(this.attributes[k]??null); }
  hasAttribute(k){ return k in this.attributes; }
  removeAttribute(k){ delete this.attributes[k]; if(['hidden','disabled'].includes(k)) this[k]=false; }
  // the tree
  get children(){ return this.childNodes.filter(n=>n.nodeType===1); }
  get firstChild(){ return this.childNodes[0]||null; }
  get lastChild(){ return this.childNodes[this.childNodes.length-1]||null; }
  get firstElementChild(){ return this.children[0]||null; }
  get lastElementChild(){ return this.children.at(-1)||null; }
  get previousElementSibling(){ const s=this.parentNode&&this.parentNode.children; return s?s[s.indexOf(this)-1]||null:null; }
  get nextSibling(){ const s=this.parentNode&&this.parentNode.childNodes; return s?s[s.indexOf(this)+1]||null:null; }
  get previousSibling(){ const s=this.parentNode&&this.parentNode.childNodes; return s?s[s.indexOf(this)-1]||null:null; }
  get parentElement(){ return this.parentNode&&this.parentNode.nodeType===1?this.parentNode:null; }
  get isConnected(){ for(let n=this;n;n=n.parentNode) if(n===document) return true; return false; }
  appendChild(n){ if(n.parentNode) n.parentNode.removeChild(n); n.parentNode=this; this.childNodes.push(n); return n; }
  append(...ns){ for(const n of ns) this.appendChild(typeof n==='string'?new Text(n):n); }
  prepend(...ns){ for(const n of ns.reverse()) this.insertBefore(typeof n==='string'?new Text(n):n,this.firstChild); }
  insertBefore(n,at){
    if(!at) return this.appendChild(n);
    if(n.parentNode) n.parentNode.removeChild(n);
    n.parentNode=this; this.childNodes.splice(this.childNodes.indexOf(at),0,n); return n;
  }
  removeChild(n){ const i=this.childNodes.indexOf(n); if(i>=0) this.childNodes.splice(i,1); n.parentNode=null; return n; }
  replaceChildren(...ns){ for(const n of this.childNodes) n.parentNode=null; this.childNodes=[]; this.append(...ns); }
  remove(i){                                     // select.remove(i) takes out its option i
    if(this.localName==='select' && i!==undefined){ const o=this.options[i]; if(o) o.remove(); return; }
    if(this.parentNode) this.parentNode.removeChild(this);
  }
  contains(n){ for(;n;n=n.parentNode) if(n===this) return true; return false; }
  get textContent(){ return this.childNodes.map(n=>n.textContent).join(''); }
  set textContent(t){ for(const n of this.childNodes) n.parentNode=null; this.childNodes=[]; if(t!==''&&t!=null) this.appendChild(new Text(t)); }
  get innerText(){ return this.textContent; }
  set innerText(t){ this.textContent=t; }
  get innerHTML(){ return this._html??this.textContent; }
  set innerHTML(h){ this.textContent=''; this._html=String(h); for(const n of parse(String(h))) this.appendChild(n); }
  // finding
  matches(sel){ return sel.split(',').some(s=>matchPath(this,s.trim().split(/\s+(?![^[]*\])/))); }
  closest(sel){ for(let n=this;n&&n.nodeType===1;n=n.parentNode) if(n.matches(sel)) return n; return null; }
  querySelectorAll(sel){ const out=[]; walk(this,n=>{ if(n!==this&&n.matches(sel)) out.push(n); }); return out; }
  querySelector(sel){ return this.querySelectorAll(sel)[0]||null; }
  getElementsByTagName(t){ return this.querySelectorAll(t); }
  // events
  addEventListener(t,f,o){ listen(this._on,t,f,o); }
  removeEventListener(t,f){ unlisten(this._on,t,f); }
  dispatchEvent(ev){ return dispatch(this,ev); }
  click(){
    if(this.disabled) return;
    if(this.localName==='input' && (this.type==='checkbox'||this.type==='radio')) this.checked=this.type==='radio'?true:!this.checked;
    dispatch(this,new Ev('click',{bubbles:true}));
    if(this.localName==='input' && (this.type==='checkbox'||this.type==='radio')) dispatch(this,new Ev('change',{bubbles:true}));
  }
  focus(){ document.activeElement=this; } blur(){ if(document.activeElement===this) document.activeElement=document.body; }
  scrollIntoView(){} setSelectionRange(){} select(){}
  showModal(){ this.open=true; } close(){ this.open=false; }                      // a <dialog>
  getBoundingClientRect(){ return {x:0,y:0,left:0,top:0,right:0,bottom:0,width:0,height:0}; }
  getClientRects(){ return []; }
  get offsetWidth(){ return 0; } get offsetHeight(){ return 0; } get clientWidth(){ return 0; } get clientHeight(){ return 0; }
  get scrollWidth(){ return 0; } get scrollHeight(){ return 0; } get offsetTop(){ return 0; } get offsetLeft(){ return 0; }
  // what a form control holds
  get value(){
    if(this.localName==='select'){ const o=this.selectedOptions[0]; return o?o.value:''; }
    if(this.localName==='option') return this._value??this.textContent;
    return this._value??(this.localName==='input'&&this.type==='checkbox'?'on':'');
  }
  set value(v){
    v=String(v);
    if(this.localName==='select'){ let hit=false; for(const o of this.options){ o.selected=!hit&&o.value===v; if(o.selected) hit=true; } return; }
    this._value=v;
  }
  get options(){ return this.localName==='select'?this.querySelectorAll('option'):undefined; }
  get selectedOptions(){
    const os=this.options||[], s=os.filter(o=>o.selected);
    return s.length?s.slice(0,1):(os[0]&&!this.multiple?[os[0]]:[]);
  }
  get selectedIndex(){ return this.options.indexOf(this.selectedOptions[0]); }
  set selectedIndex(i){ this.options.forEach((o,j)=>{ o.selected=j===i; }); }
  add(o,before){ this.insertBefore(o,before&&before.nodeType?before:null); }
  get text(){ return this.textContent; }
}
function walk(n,f){ for(const c of n.childNodes) if(c.nodeType===1){ f(c); walk(c,f); } }
// "#a .b": .b somewhere inside #a
function matchPath(el,path){
  if(!matchOne(el,path.at(-1))) return false;
  let n=el.parentNode;
  for(const s of path.slice(0,-1).reverse()){
    while(n && n.nodeType===1 && !matchOne(n,s)) n=n.parentNode;
    if(!n || n.nodeType!==1) return false;
    n=n.parentNode;
  }
  return true;
}
// one compound selector: tag, .class, #id, [attr] or [attr="v"], :checked
function matchOne(el,s){
  const m=/^([a-z0-9]*)((?:[.#][\w-]+|\[[^\]]+\]|:checked)*)$/i.exec(s);
  if(!m) throw new Error('the stand-in browser does not know the selector '+s);
  if(m[1] && el.localName!==m[1].toLowerCase()) return false;
  for(const p of m[2].match(/[.#][\w-]+|\[[^\]]+\]|:checked/g)||[]){
    if(p[0]==='.' && !el.classList.contains(p.slice(1))) return false;
    if(p[0]==='#' && el.id!==p.slice(1)) return false;
    if(p===':checked' && !el.checked) return false;
    if(p[0]==='['){ const [, k, v]=/^\[([\w-]+)(?:="?([^"\]]*)"?)?\]$/.exec(p); if(!(k in el.attributes) || (v!=null && el.attributes[k]!==v)) return false; }
  }
  return true;
}
// a page's markup into nodes (well-formed HTML, as ours is)
export function parse(html){
  const root=new Elem('#root'); let cur=root, i=0;
  while(i<html.length){
    if(html.startsWith('<!--',i)){ i=html.indexOf('-->',i)+3; continue; }
    if(html.startsWith('<!',i)){ i=html.indexOf('>',i)+1; continue; }
    if(html[i]==='<' && html[i+1]==='/'){ const j=html.indexOf('>',i); const tag=html.slice(i+2,j).trim().toLowerCase();
      for(let n=cur;n!==root;n=n.parentNode) if(n.localName===tag){ cur=n.parentNode; break; }
      i=j+1; continue; }
    if(html[i]==='<' && /[a-z]/i.test(html[i+1]||'')){
      const m=/^<([a-zA-Z][\w-]*)((?:\s+[^\s=>/]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>/.exec(html.slice(i));
      if(!m){ cur.appendChild(new Text(html[i])); i++; continue; }
      const attrs={}; for(const a of m[2].matchAll(/([^\s=>/]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?/g)) attrs[a[1].toLowerCase()]=a[2]==null?'':unent(a[2].replace(/^["']|["']$/g,''));
      const tag=m[1].toLowerCase(), el=new Elem(tag,attrs);
      cur.appendChild(el); i+=m[0].length;
      if(RAW.has(tag)){ const j=html.toLowerCase().indexOf('</'+tag,i); const t=html.slice(i,j); if(t) el.appendChild(new Text(tag==='textarea'?unent(t):t));
        if(tag==='textarea') el._value=unent(t); i=html.indexOf('>',j)+1; continue; }
      if(!VOID.has(tag) && !m[3]) cur=el;
      continue;
    }
    const j=html.indexOf('<',i); const t=html.slice(i,j<0?html.length:j); if(t) cur.appendChild(new Text(unent(t))); i=j<0?html.length:j;
  }
  const out=root.childNodes.slice(); for(const n of out) n.parentNode=null; return out;
}

// ---- the document: index.html's own body
class Doc extends Elem{
  constructor(){ super('#document'); this.nodeType=9; this.visibilityState='visible'; this.hidden=false; this.title='';
    this.fonts={ready:Promise.resolve()}; }
  getElementById(id){ let hit=null; walk(this,n=>{ if(!hit && n.id===id) hit=n; }); return hit; }
  createElement(t){ return new Elem(t.toLowerCase()); }
  createTextNode(t){ return new Text(t); }
  createDocumentFragment(){ return new Elem('#fragment'); }
  get body(){ return this.querySelector('body'); }
  get documentElement(){ return this.querySelector('html'); }
}
export const document=globalThis.document=new Doc();
/** The page's markup, fresh: what index.html has, with no script run on it. */
export function loadMarkup(file=path.join(ROOT,'app','index.html')){
  const html=fs.readFileSync(file,'utf8');
  document.replaceChildren(...parse(html.replace(/<script[\s\S]*?<\/script>/gi,'')));
  document.activeElement=document.body;
}
loadMarkup();

// ---- the window
const winOn={};
Object.assign(globalThis,{
  window:globalThis, self:globalThis, innerWidth:1280, innerHeight:800, devicePixelRatio:1, isSecureContext:true,
  addEventListener:(t,f,o)=>listen(winOn,t,f,o), removeEventListener:(t,f)=>unlisten(winOn,t,f),
  dispatchEvent:ev=>{ ev.target=globalThis; for(const l of [...(winOn[ev.type]||[])]) l.fn(ev); return true; },
  location:{protocol:'http:', host:'localhost:5000', hostname:'localhost', origin:'http://localhost:5000', pathname:'/', search:'', hash:'',
            reload(){ B.reloaded=(B.reloaded||0)+1; }},
  history:{replaceState(){}, pushState(){}},
  matchMedia:q=>({matches:false, media:q, addEventListener(){}, removeEventListener(){}, addListener(){}, removeListener(){}}),
  getComputedStyle:()=>new Proxy({},{get:(o,k)=>k==='getPropertyValue'?()=>'':''}),
  open:(...a)=>{ B.opened.push(a); return B.window||null; },
  confirm:()=>true, alert:()=>{}, prompt:()=>null,
  MutationObserver:class{ constructor(f){ this.f=f; } observe(){} disconnect(){} takeRecords(){ return []; } },
  PerformanceObserver:class{ observe(){ throw new TypeError('no long tasks here'); } disconnect(){} },
  Option:class{ constructor(text='',value,dflt,sel){ const o=new Elem('option'); o.textContent=text; if(value!==undefined) o._value=String(value); o.selected=!!sel; return o; } },
});
function store(o){ return {getItem:k=>k in o?o[k]:null, setItem:(k,v)=>{ o[k]=String(v); }, removeItem:k=>{ delete o[k]; },
                           clear:()=>{ for(const k of Object.keys(o)) delete o[k]; }, key:i=>Object.keys(o)[i]??null, get length(){ return Object.keys(o).length; }}; }
Object.defineProperty(globalThis,'localStorage',{configurable:true,value:store(B.storage)});
Object.defineProperty(globalThis,'sessionStorage',{configurable:true,value:store(B.session)});
// The microphones and outputs: B.devices, null where a test does not care. One that is asked for by
// its id and is not there is refused as Chromium refuses it, with no message.
const devicesOn={}, inputs=()=>B.devices.filter(d=>d.kind==='audioinput');
export const device=(kind,deviceId,label=deviceId)=>({kind:'audio'+kind,deviceId,label});
function takeMic(id){
  if(!B.devices) return new MediaStream();
  const d=id?inputs().find(d=>d.deviceId===id):inputs()[0];
  if(!d) throw Object.assign(new Error(id?'':'Requested device not found'),{name:id?'OverconstrainedError':'NotFoundError'});
  const s=new MediaStream(d.deviceId,d.label); B.mics=(B.mics||[]).concat(s); return s;
}
/** The computer has these devices from now on: a microphone that is gone ends, and the browser says
 *  that they changed. */
export async function plugged(devices){
  B.devices=devices;
  for(const s of B.mics||[]) if(devices && !s.stopped && !inputs().some(d=>d.deviceId===s.id)) s.unplug();
  for(const l of devicesOn.devicechange||[]) l.fn({type:'devicechange'});
  await settle();
}
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{
  userAgent:'node', language:'en',
  mediaDevices:{enumerateDevices:async()=>B.devices||[], getUserMedia:async c=>B.openMic?B.openMic(c):takeMic(c.audio.deviceId?.exact),
                addEventListener(t,f){ listen(devicesOn,t,f); }},
  clipboard:{writeText:async t=>{ B.clipboard=t; }},
}});

// ---- the network: fetch() asks B.answer(url, options), or gets {} back
globalThis.fetch=async(url,o={})=>{
  const call={url:String(url), method:(o.method||'GET').toUpperCase(), body:o.body}; B.fetches.push(call);
  const got=B.answer?await B.answer(call.url,o):undefined;
  if(got instanceof Error) throw got;
  const body=got===undefined?{}:got;
  return {ok:true, status:200, headers:{get:()=>null}, json:async()=>JSON.parse(JSON.stringify(body)), text:async()=>JSON.stringify(body),
          blob:async()=>new Blob([JSON.stringify(body)])};
};
export class FakeSocket{
  constructor(url){ this.url=url; this.readyState=0; this.sent=[]; this.binaryType='blob'; B.sockets.push(this); }
  send(x){ this.sent.push(x); }
  close(){ this.readyState=3; }
  // what the test does to it
  up(){ this.readyState=1; this.onopen&&this.onopen({}); }
  say(m){ this.onmessage&&this.onmessage({data:typeof m==='string'?m:JSON.stringify(m)}); }
  drop(){ this.readyState=3; this.onclose&&this.onclose({}); }
}
FakeSocket.CONNECTING=0; FakeSocket.OPEN=1; FakeSocket.CLOSING=2; FakeSocket.CLOSED=3;
globalThis.WebSocket=FakeSocket;

// ---- audio
class MediaStream{                                // one microphone, by its id and name
  constructor(id='',label=''){ this.id=id; this.track={label, readyState:'live', onended:null, stop(){ this.readyState='ended'; }}; }
  get stopped(){ return this.track.readyState==='ended'; }
  getTracks(){ return [this.track]; } getAudioTracks(){ return [this.track]; }
  unplug(){ this.track.stop(); this.track.onended?.({}); }
}
globalThis.MediaStream=MediaStream;
globalThis.HTMLMediaElement=class{ setSinkId(){ return Promise.resolve(); } };
export class FakeAudio extends Elem{
  constructor(src){ super('audio'); this.src=src||''; this.currentTime=0; this.paused=true; this.muted=false; this.sinkId=''; this.playbackRate=1; this.played=[]; this.ranges=[];
    this.buffered={get length(){ return 0; }, start:()=>0, end:()=>0}; B.audio=(B.audio||[]).concat(this); }
  play(){ this.paused=false; this.played.push(this.src); return Promise.resolve(); }
  pause(){ if(this.paused) return; this.paused=true; this.dispatchEvent(new Ev('pause')); }
  async setSinkId(id){ if(id && B.devices && !B.devices.some(d=>d.deviceId===id)) throw new Error('Requested device not found'); this.sinkId=id; }
  load(){}
}
globalThis.Audio=FakeAudio;
const createElement=Doc.prototype.createElement;
Doc.prototype.createElement=function(t){ return /^audio$/i.test(t)?new FakeAudio():createElement.call(this,t); };
globalThis.MediaSource=class{
  constructor(){ this.readyState='closed'; this.sourceBuffers=[]; this._on={}; }
  static isTypeSupported(){ return true; }
  addEventListener(t,f){ listen(this._on,t,f); } removeEventListener(t,f){ unlisten(this._on,t,f); }
  addSourceBuffer(){ const sb={updating:false, appended:[], buffered:{length:0,start:()=>0,end:()=>0}, _on:{},
    appendBuffer(b){ this.appended.push(b); }, remove(){}, abort(){}, addEventListener(t,f){ listen(this._on,t,f); }};
    this.sourceBuffers.push(sb); return sb; }
  endOfStream(){}
};
class AudioCtx{
  constructor(){ this.state='running'; this.sampleRate=48000; this.currentTime=0; this.destination={};
    this.audioWorklet={addModule:async u=>{ B.worklets=(B.worklets||[]).concat(u); }}; B.contexts=(B.contexts||[]).concat(this); }
  resume(){ this.state='running'; return Promise.resolve(); }
  close(){ this.state='closed'; return Promise.resolve(); }
  createMediaStreamSource(stream){ const n={stream, on:false, connect(x){ n.on=true; return x; }, disconnect(){ n.on=false; }}; B.sources=(B.sources||[]).concat(n); return n; }
  createGain(){ return {gain:{value:1}, connect:n=>n, disconnect(){}}; }
  decodeAudioData(){ return Promise.reject(new Error('no decoding in the stand-in')); }
}
globalThis.AudioContext=AudioCtx;
globalThis.AudioWorkletNode=class{ constructor(ctx,name){ this.name=name; this.port={postMessage(){}, onmessage:null}; B.nodes=(B.nodes||[]).concat(this); }
  connect(n){ return n; } disconnect(){} };
const objectURL=URL.createObjectURL;
let urlN=0;
URL.createObjectURL=o=>o instanceof Blob?objectURL(o):'blob:stand-in/'+(++urlN);
URL.revokeObjectURL=()=>{};
