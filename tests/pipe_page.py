"""The way from Soniox's words to captions as the page does it and as the server's pipeline
does (aron/pipeline), behind one set of calls: the same input, event by event, and what each
made of it.

PagePipe lifts the page's own code, verbatim, and runs it in the embedded engine on a fake
clock, over a stand-in for the browser (a little DOM, timers, fetch, the stream's socket).
APP_HTML names another copy of the page.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from aron import js                                                   # noqa: E402
from aron.pipeline.core import Pipeline                               # noqa: E402
from aron.pipeline.model import Config                                # noqa: E402
from mic_page import MiniRacer, cut, page_source                      # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "validation", "v2"))
from v2_cut import page_cuts, weights                                 # noqa: E402

BROWSER = r"""
var NOW=1000, FX=[], timers=[], tid=0, socks=[], asks=[], askN=0;
var performance={now:()=>NOW, timeOrigin:0};
Date={now:()=>NOW};
function epochNow(){ return NOW; }
function setTimeout(fn,ms){ timers.push({id:++tid, at:NOW+(ms||0), fn, n:tid}); return tid; }
function clearTimeout(id){ timers=timers.filter(t=>t.id!==id); }
function AbortController(){ const s={aborted:false, l:[], addEventListener(t,f){ this.l.push(f); }};
  this.signal=s; this.abort=()=>{ if(!s.aborted){ s.aborted=true; s.l.forEach(f=>f()); } }; }
function TextDecoder(){ this.decode=x=>x||''; }
function aborted(){ const e=new Error('aborted'); e.name='AbortError'; return e; }
// A call: answered at once (answer), or a translator's answer line by line (line, end), which
// is read as the page reads it. Given up (abort) while it is still coming: drop.
function Ask(n,pump){ this.n=n; this.pump=pump; this.q=[]; this.wait=null; this.over=false; this.fail=null; this.done=false; this.stream=false; this.ended=false; }
Ask.prototype.feed=function(){ const w=this.wait; if(!w) return;
  if(this.q.length){ this.wait=null; w.res({done:false,value:this.q.shift()}); }
  else if(this.fail){ this.wait=null; w.rej(this.fail); }
  else if(this.over){ this.wait=null; w.res({done:true}); } };
Ask.prototype.open=function(){ if(this.done) return; this.done=this.stream=true; const a=this;
  this.res({ok:true, body:{getReader:()=>({read:()=>new Promise((res,rej)=>{ a.wait={res,rej}; a.feed(); })})}}); };
function fetch(url,o){
  const body=JSON.parse(o.body||'{}'), what={'/route':'route','/translate':'translate','/quote-check':'quote'}[url];
  if(!what){ if(url==='/history') FX.push(['history',body]); return Promise.resolve({ok:true,json:async()=>({})}); }
  if(what==='translate') for(const k of ['voice_due_s','voice_cap','voice_seg']) delete body[k];   // the voice: the engine's to add
  const a=new Ask(++askN, what==='translate' && !body.flagged); asks.push(a); FX.push(['ask',a.n,what,body]);
  return new Promise((res,rej)=>{ a.res=res; a.rej=rej;
    o.signal.addEventListener('abort',()=>{
      if(!a.done){ a.done=true; FX.push(['drop',a.n]); rej(aborted()); }
      else if(a.stream && !a.ended){ a.ended=true; FX.push(['drop',a.n]); a.fail=aborted(); a.feed(); } }); });
}
function voiceFetch(url,o){ return fetch(url,o); }
function WebSocket(){ this.readyState=0; socks.push(this); FX.push(['stream','open']); }
WebSocket.prototype.send=function(x){ if(typeof x!=='string') return; const m=JSON.parse(x);
  if(m.type==='packet') FX.push(['packet',m.id,m.text,m.prev]); else if(m.type==='finalize') FX.push(['stream','finalize']); };
WebSocket.prototype.close=function(){ this.readyState=3; };
function Elem(tag){ this.nodeType=1; this.childNodes=[]; this.className=''; this.dataset={}; this.style={}; this.up=null;
  this.classList={add:c=>{ if(!this.has(c)) this.className+=' '+c; }, remove:c=>{ this.className=this.className.split(' ').filter(x=>x!==c).join(' '); },
    contains:c=>this.has(c), toggle(){}}; }
Elem.prototype={
  has(c){ return this.className.split(' ').includes(c); },
  get firstChild(){ return this.childNodes[0]||null; },
  get isConnected(){ let e=this; while(e){ if(e===transcript) return true; e=e.up; } return false; },
  get textContent(){ return this.childNodes.map(n=>n.nodeType===3?n.nodeValue:n.textContent).join(''); },
  set textContent(t){ for(const n of this.childNodes) n.up=null; this.childNodes=[]; if(t!=='') this.appendChild(document.createTextNode(String(t))); },
  appendChild(n){ n.up=this; this.childNodes.push(n); return n; },
  append(...ns){ for(const n of ns) this.appendChild(n); },
  insertBefore(n,at){ n.up=this; const i=at?this.childNodes.indexOf(at):this.childNodes.length; this.childNodes.splice(i,0,n); return n; },
  all(cls){ const out=[]; for(const n of this.childNodes) if(n.nodeType===1){ if(cls.every(c=>n.has(c))) out.push(n); out.push(...n.all(cls)); } return out; },
  querySelectorAll(q){ return this.all(q.split('.').filter(Boolean)); },
  querySelector(q){ return this.querySelectorAll(q)[0]||null; },
  setAttribute(){}, addEventListener(t,f){ (this.on||(this.on={}))[t]=f; }, removeEventListener(){}, focus(){}, setSelectionRange(){},
};
var document={createTextNode:t=>({nodeType:3,nodeValue:t,up:null}), createElement:t=>new Elem(t), addEventListener(){}, hidden:false};
var transcript=new Elem('div'), statusEl={textContent:''}, location={protocol:'http:',host:'x'};
var STORE={}, localStorage={getItem:k=>k in STORE?STORE[k]:null, setItem:(k,v)=>{ STORE[k]=v; if(k==='ct_home_lang') FX.push(['home',v]); }};
var QUIET=/^(Soniox stream|Soniox re-handshake|replayed |listening |languages →|started fresh)/;
function log(level,msg){ if(!QUIET.test(msg)) FX.push(['log',level,msg]); }
"""

# What the lifted code calls, and is not part of it.
STUBS = r"""
var caps={stt_stream:true, languages:{}, ear_wait_ms:700}, LANG_NAMES={}, modelSel={value:'none-fast'}, routerBox={checked:false}, EARS=[], earLabels={};
var J={rows:[],events:[],dirty:false}, CACHE={}, mtDot='mt', listening=false, sonioxCtx={sampleRate:48000}, sonioxNode=null, sonioxSrc=null, micStream=null;
var lastSpeechAt=0, seqCounter=0, segCount=0, serviceMode='speaking', autoFlip=true, castSeq=0, PACE_MIN=25;
var lastModeAt=0, levelEl={style:{}}, replayURLs=new Set(), paceEl={value:'2'}, ttsDot='tts';
var ttsBox={checked:false}, reducedMotion={matches:true}, RT={checks:0,slow:0,sent:0,why:{},mtFail:0,earAsk:0,earGot:0};
const MODE_LABEL={speaking:'Speaking',singing:'Music',prayer:'Prayer'};
const MODE_NOTE={singing:'(music — not translated)',prayer:'(communal prayer — not translated)'};
function translatingNow(){ return serviceMode==='speaking'; }
function noteLat(k,ms){ if(isFinite(ms)&&ms>=0) FX.push(['lat',k,ms]); }
function noteReason(r){ if(r) FX.push(['reason',r]); }
function caption(kind,id,text,lang,src,t){ FX.push(['caption',kind,id,text,lang||null,src==null?null:src,t==null?null:t]); }
function speakCaption(text,el,segId,lang){ FX.push(['say',segId,text,lang,el.j&&el.j.spoke!=null?el.j.spoke:null]); }
function inkSeg(id,spoken){ FX.push(['shown',id,spoken]); }
function inkLanded(){}
function setDot(dot,state,text){ if(dot===mtDot && !/responding$/.test(text)) FX.push(['light',state,text]); }
function setCacheLight(c,m){ FX.push(['cache',c==null?null:c,m]); }
function allHeard(){ return true; } function heardLang(){ return true; } function langUsable(){ return true; } function voiceCan(){ return true; }
function selectedEars(){ return EARS; } function earWaitMs(){ return Math.max(0, Math.min(1500, +caps.ear_wait_ms||0)); }
function readingsOn(){ return EARS.length>0; }
function epAdjust(){ return 0; } function epSensitivity(){ return 0; } function sxModel(){ return 'm'; }
function sonioxTranslateWanted(){ return true; } function sttHints(){ return []; } function dirLabel(){ return ''; }
function setStreamLight(){} function renderLangUI(){} function saveSettings(){} function syncRouterUI(){} function nudgeInRow(){}
function scheduleLatRender(){} function mdReset(){} function pgReset(){} function renderModeUI(){} function setListenUI(){} function micListen(){}
function jListen(){} function jTouch(){} function jEvent(){} function clearOutputs(){} function resetAudioTickets(){} function clearSpeaking(){}
function resetLat(){ Object.assign(RT,{checks:0,slow:0,sent:0,why:{},mtFail:0,earAsk:0,earGot:0}); }
function voiceName(){ return 'voice'; } function openAudioTicket(){ return 0; } function closeAudioTicket(){} function voiceDueS(){ return null; }
function ttsParams(){ return {}; } function webPublishing(){ return false; } function voiceOnChan(){ return false; } function publishSegAudio(){}
function addReplay(el,text,clips,lang){ if(lang) el._tgtLang=lang; } function inkDrop(){} function audioSlice(){} function projectSeg(){}
function b64Bytes(){ return new Uint8Array(0); } function partsToClipURL(){ return null; } function capOpen(){ return null; } function capEnd(){}
function engineSocket(){ return false; } function engineLikely(){ return false; } function engineTook(){ return false; } function engineOurs(){ return false; } function engineOn(){ return false; }
function recOnChan(){ return false; }
var micManual=false, URL={revokeObjectURL(){}}, jSent={};
"""

CALLS = r"""
var PIPE={
  at(t){ NOW=t; },
  start(){ sonioxCtx={sampleRate:48000}; %START% },
  stop(){ stop(); },
  mic(mode,why){ serviceMode=mode; applyPipelineGate(why); },
  open(){ const s=socks[socks.length-1]; if(s && sonioxWS===s && !s.readyState){ s.readyState=1; s.onopen(); return true; } return false; },
  reconnect(){ if(!listening || sonioxSuspended || sonioxWS) return false; clearSonioxRetry(); connectSonioxSocket(); return true; },
  tap(id){ this.raw({tap:id}); },
  lost(){ const s=sonioxWS; if(s && s.onclose){ s.readyState=3; s.onclose(); } },
  ear(id,name,text){ this.raw({packet_ear:name,id,text}); },
  raw(m){ if(sonioxWS && sonioxWS.onmessage) sonioxWS.onmessage({data:JSON.stringify(m)}); },
  soniox(m,sent,at){ sttAudioMs=sent; sttAudioAt=at; this.raw(m); },
  line(n,m){ const a=asks[n-1]; if(a.ended) return; a.open(); a.q.push(JSON.stringify(m)+'\n'); a.feed(); },
  end(n){ const a=asks[n-1]; if(a.ended) return; a.open(); a.over=a.ended=true; a.feed(); },
  edit(cap,text){ const cell=transcript.all(['line','tgt','editable']).find(c=>c._segId===cap); if(!cell || cell.dataset.editing) return;
    beginEdit(cell); const ta=cell.childNodes[0]; ta.value=text; ta.on.keydown({key:'Enter',shiftKey:false,preventDefault(){}}); },
  answer(n,d){
    const a=asks[n-1]; if(a.ended) return;
    if(a.stream){ a.fail=new Error('network'); a.ended=true; a.feed(); return; }          // broken while it came
    if(a.done) return; a.done=true;
    if(a.pump && d!==null && !/^HTTP/.test(d.error)){ a.rej(new Error(d.error)); return; }
    if(d===null) a.rej(new Error('network'));
    else if(d.error!==undefined && /^HTTP/.test(d.error)) a.res({ok:false,status:d.error.slice(5),json:async()=>{ throw new Error('no body'); }});
    else{
      const line=JSON.stringify(d.error!==undefined?{type:'error',error:d.error}:{type:'final',...d})+'\n'; let done=false;
      a.res({ok:true, json:async()=>JSON.parse(JSON.stringify(d)), body:{getReader:()=>({read:async()=>done?{done:true}:(done=true,{done:false,value:line})})}});
    } },
  caps(){ return timers.filter(t=>/abort/.test(String(t.fn))).map(t=>t.at).sort((a,b)=>a-b); },
  due(){ return timers.length?Math.min(...timers.map(t=>t.at)):null; },
  fire(){ timers.sort((a,b)=>a.at-b.at||a.n-b.n); const t=timers.shift(); NOW=t.at; t.fn(); },
  set(c){ if('langs' in c) setLangs(c.langs,{restart:false}); if('auto_flip' in c) autoFlip=c.auto_flip;
    if('model' in c) modelSel.value=c.model; if('router' in c){ routerBox.checked=c.router; caps.router=true; }
    if('min_chars' in c) PACE_MIN=c.min_chars; if('pace' in c) paceEl.value=String(c.pace); if('ears' in c) EARS=c.ears; if('ear_labels' in c) earLabels=c.ear_labels; if('names' in c) LANG_NAMES=c.names;
    for(const k of ['tongue_gate','quote_judge','router_timeout_ms','router_unsure','ear_wait_ms']) if(k in c) caps[k]=c[k]; },
  swap(){ swapDirection(); },
  clear(){ clearCaptions(); },
  clear_wall(){ clearWall(); },
  fresh(){ startFresh(); },
  look(){ const fx=FX; FX=[]; return JSON.stringify([fx,PIPE.due(),sonioxWS?['opening','open','',''][sonioxWS.readyState]:'']); },
  rows(){ return JSON.stringify(J.rows); },
  state(){ return JSON.stringify({pending:sxPending(), lang:nvLang, src:activeSrc, auto:autoFlip, home:homeLang, tally:RT, commits:recentCommits,
    segments:segCount, last:lastCap&&[lastCap.segId,lastCap.tgt,cellText(lastCap.el)], open:qOpen&&[qOpen.segId,qOpen.n,qOpen.words,qOpen.tgt],
    ctx:routerCtx, bare:[sxBareWords,sxBareRun,sxDryAt], held:sonioxSuspended, tap:sxTapId, langs:sonioxLangs, live:sonioxRowSeq, caps:PIPE.caps(),
    queue:pending.map(u=>[u.seq,u.text,u.srcSeq,u.target]), gate:translating, tries, retry:retry&&retry.segId, cursor:[...sxFinal.slice(0,sxSent)].length, audio:sxAudioMs,
    idle:!!sonioxIdleTimer, sent:recentDispatched.map(d=>d.k),
    wet:[wetDebt,sxTailRaw,wetSkipWords,wetSkipChars,wetSaid,wetGot,wetCuts,wetRevised,wetWords.map(w=>[w.text,w.heard]),wetPartial],
     view:[...srcRows].map(([seq,r])=>{ const t=r.el.childNodes.find(n=>n.nodeType===3), p=r.el.querySelector('.prov');
       return [seq, r.j.src!=null?[r.j.src]:[t&&t.nodeValue!=='…'?t.nodeValue:'', p?p.textContent:''], cellText(r.tgtEl), r.tgtEl.has('skip')]; })}); },
};
"""


MODELS = weights()                                 # the cut classifier's, which the page fetched
LONE = re.compile("[\ud800-\udfff]|\\\\ud[89a-f][0-9a-f]{2}")        # half a character, where a log line was cut


def fn(html, name):
    """A top-level function, whole."""
    m = re.search(r"^(?:async )?function " + name + r"\(", html, re.M)
    a, line = m.start(), html[m.start():html.index("\n", m.start())]
    if line.count("{") == line.count("}"):
        return line
    return html[a:html.index("\n}", a) + 2]


def lifted(html):
    start = fn(html, "startSonioxStream")
    start = start[start.index("  sxFinal='';"):start.index("  log('info','listening")]
    return "\n".join([
        BROWSER, STUBS,
        "let langs=['en'];const MAX_LANGS=2;let activeSrc='',lastPairSrc='';",
        *(fn(html, f) for f in ("sessionPair", "otherSide", "unitTarget", "setLangs", "swapDirection", "nativeMode", "nvFast", "routerOn", "sxCaption",
                                "earClueFields", "jRow", "jDone", "cellText", "clearCaptions", "clearWall", "startFresh", "wallDead", "stop",
                                "addSrcRow", "setSrcLine", "tgtCellForSeq", "addTgtRow", "setTgtLine", "badge", "langBadge", "canHear", "hearOn",
                                "jVoice", "beginEdit")),
        "let wallDeadUpTo=0;const srcRows=new Map();const HEAR_MODEL='gemini-3.6-flash';",
        cut(html, "const PACE=[", "function gainLin(){"),
        "function minUnitChars(){ return PACE_MIN; }",           # the page sends it: the Pace stop's floor
        "let sonioxWS=null;",
        cut(html, "let sxFinal='';        // append-only", "// How much text a unit needs"),
        cut(html, "const LID_MIN_CHARS=40;", "// ---- pipeline gate"),
        cut(html, "let sonioxSuspended=false;", "async function startSonioxStream"),
        cut(html, "let sonioxRetries=0", "// ---- prayer detector (experimental)"),
        cut(html, "let SX_BARE_WORDS=40;", "// ---- the experimental cut rules") if "// ---- the experimental cut rules" in html
        else cut(html, "let SX_BARE_WORDS=40;", "let CUT_MODELS=null;"),
        cut(html, "let CUT_MODELS=null;", "function nthTerminalEnd(text,n){"),
        cut(html, "function nthTerminalEnd(text,n){", "// ---- \"none\": Soniox's live translation IS the caption"),
        cut(html, "const NV_IDLE_MS=3500;", "// ---- the voice on the channel"),
        cut(html, "let unitSeq=0;", "// Live feed to the projector window"),
        cut(html, "const STALL_MS=4000", "// ---- transcript (one scrolling 2-column grid"),
        CALLS.replace("%START%", start)])


class PagePipe:
    """The page's own code."""

    def __init__(self, path=None, home=""):
        self.js, self._due, self.link = MiniRacer(), None, ""
        try:
            self.js.eval(lifted(page_source(path)) + f";homeLang={json.dumps(home)};CUT_MODELS={json.dumps(MODELS)};undefined")
        except Exception:
            self.close()
            raise

    def close(self):
        self.js.close()                    # left open, it can hang Python's exit

    def do(self, t, call, *args):
        self.js.eval(f"PIPE.at({json.dumps(t)});PIPE.{call}({','.join(json.dumps(a) for a in args)});undefined")
        return self._look()

    def _look(self):
        """What came of it (promises have run by now), and how the stream stands: opening, open."""
        fx, self._due, self.link = json.loads(LONE.sub("", self.js.eval("PIPE.look()")))
        return fx

    def due(self):
        return self._due

    def fire(self):
        self.js.eval("PIPE.fire();undefined")
        return [e for e in self._look() if e != ["stream", "open"]]      # a retry: the stream's owner's, not the pipeline's

    def reconnect(self, t):
        """A stream lost, opened again before this page's own retry was due (a page reloaded):
        False if this page would not open one at all."""
        ok = self.js.eval(f"PIPE.at({json.dumps(t)});PIPE.reconnect()")
        return [e for e in self._look() if e != ["stream", "open"]] if ok else False

    def rows(self):
        return json.loads(self.js.eval("PIPE.rows()"))

    def state(self):
        return json.loads(self.js.eval("PIPE.state()"))


def as_the_page(pipe, models=None):
    """The line before the wall as the page had it: one request a line and 4 s for it, whatever it says is the caption, and
    the server kept what the Model wrote for the next (aron/pipeline/router.py does otherwise since 2026-12-28). And cut as
    the page did, with these weights of its classifier or none (validation/v2/v2_cut.py)."""
    page_cuts(pipe, models)
    router, remember = pipe.router, pipe.router._remember
    pipe.answers.patience = lambda model, wait=0: (None, 4000)
    router._unfit = lambda s, text: ""
    router._remember = lambda s, got: None if got else remember(s, got)
    return pipe


class PortPipe:
    """The server's pipeline, its effects and state as the page's are told."""

    def __init__(self, home="", models=MODELS):
        self.pipe, self.home, self.timers, self.n, self.t, self.models = None, home, {}, 0, 1000, models
        self.view, self.seqs, self.said, self.j = {}, {}, {}, {}     # what a page would show, of the effects alone

    def close(self):
        pass

    def do(self, t, call, *args):
        self.t = t
        if self.pipe is None:              # its settings are known when it is made, as the page's are when it loads
            self.pipe = as_the_page(Pipeline(Config(**args[0]), self.home), self.models)
            return []
        names = {"mic": ("mode", "why"), "tap": ("tap",), "ear": ("seq", "name", "text"), "answer": ("call", "data"),
                 "line": ("call", "line"), "end": ("call",), "edit": ("cap", "text")}
        if call == "soniox":
            msg, sent, at = args
            data = {"msg": msg, "audio": (sent, t - at) if at else None}
        elif call == "set":
            data = args[0]
        else:
            data = dict(zip(names.get(call, ()), args))
        fx = self.pipe.handle(t, t, call, **data)
        if call in ("clear", "fresh"):
            self.view, self.seqs, self.said = {}, {}, {}
        return self._took(fx)

    def _see(self, e):
        """[what was heard, or the live row's [text, tail]], the caption, held."""
        if e[0] == "row":
            self.j[e[1]["n"]] = e[1]
        if e[0] == "row" and e[2] and "seq" in e[1]:
            j = e[1]
            v = self.view.setdefault(j["seq"], [["", ""], "", False])
            self.seqs[j["n"]] = j["seq"]
            if "src" in j:
                v[0] = [j["src"]]
        elif e[0] == "live":
            self.view[e[1]][0] = [e[2] if e[2].strip(js.SPACES) else "", e[3]]
        elif e[0] == "held":
            self.view[e[1]][1:] = [e[2], True]
        elif e[0] == "caption" and e[1] == "final" and e[7] in self.seqs:
            self.said[e[2]] = v = self.view[self.seqs[e[7]]]         # n: rows of the transcript as it stands
            empty = not e[3].strip(js.SPACES) and self.j.get(e[7], {}).get("why") == "translator"
            v[1:] = ["(empty)" if empty else e[3].strip(js.SPACES), False]          # a translator's cell says so
        elif e[0] == "caption" and e[1] in ("fix", "edit") and e[2] in self.said:
            self.said[e[2]][1] = e[3].strip(js.SPACES)
        elif e[0] in ("draft", "failed") and e[1] in self.seqs:   # a translation coming in, or what went wrong
            self.view[self.seqs[e[1]]][1:] = [e[2].strip(js.SPACES), False]

    def _took(self, fx):
        out = []
        for e in fx:
            self._see(e)
            if e[0] == "caption":
                e = e[:7] if e[1] != "edit" else (*e[:4], None, None, None)      # an edit names no language: the wall keeps the final's
            if e[0] == "timer":
                self.n += 1
                self.timers[e[1]] = (self.t + e[2], self.n)
            elif e[0] == "cancel":
                self.timers.pop(e[1], None)
            elif e == ("stream", "reopen"):
                out.append(["stream", "open"])
            elif e[0] == "light" and isinstance(e[2], str) and e[2].endswith("responding"):
                pass                                     # the page's harness does not tell these
            elif e[0] not in ("row", "live", "held", "direction", "auto_flip", "draft", "failed", "revised", "trouble") and e != ("stream", "close"):
                out.append(json.loads(json.dumps(e)))
        return out

    def due(self):
        return min(self.timers.values())[0] if self.timers else None

    def fire(self):
        name = min(self.timers, key=self.timers.get)
        at, _ = self.timers.pop(name)
        self.t = at
        return self._took(self.pipe.handle(at, at, "timer", name=name))

    def rows(self):
        return [{k: v for k, v in j.items() if k != "late"} for j in json.loads(json.dumps(self.pipe.lines))]

    def state(self):
        p, w, q = self.pipe, self.pipe.words, self.pipe.quotes.open
        return json.loads(json.dumps({
            "pending": w.text, "lang": p._lang, "src": p.direction.src, "auto": p.cfg.auto_flip, "home": p.gate.home,
            "tally": {k: v for k, v in p.router.tally.items() if k not in ("again", "backup")},
            "commits": p.commits._newest, "segments": p.segments, "last": p.last and [p.last.id, p.last.lang, p.last.text],
            "open": q and [q.cap.id, q.n, q.words, q.cap.lang], "ctx": p.router._ctx, "bare": [p._bare, p._run, p._dry_at], "held": p.held,
            "tap": p.tap, "langs": w.langs, "live": p._live.seq if p._live else 0,
            "caps": sorted(t for k, (t, _) in self.timers.items() if k.split(" ")[0] in ("call", "audio", "retry")),   # the page's that abort
            "queue": [[u.seq, u.text, u.row, u.target] for u in p.pump.pending], "gate": p.pump.translating,
            "tries": int(bool(p.pump.retry) or any("again" in c.asked.whom and not c.committed and not c.old for c in p.pump.calls.values())),
            "retry": f"s{p.pump.retry[2]}" if p.pump.retry else None, "cursor": w.sent, "audio": p.audio_ms, "idle": bool(p._idle),
            "sent": [d[0] for d in p.pump.dispatched._newest],
            "wet": [p.wet.debt, p.wet.tail, p.wet.skip_words, js.length(p.wet.partial[:p.wet.skip_chars]), p.wet.said, p.wet.got, p.wet.cuts, p.wet.revised,
                    [list(w) for w in p.wet.words], p.wet.partial],
            "view": [[seq, *v] for seq, v in sorted(self.view.items())]}))
