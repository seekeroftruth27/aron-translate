"""The Mic as the page decides it and as the server does (aron/mic.py), behind one set of
calls, so the same tests and the same traces run against both.

PageMic lifts the page's own code, verbatim, and runs it in the embedded engine on a fake
clock; only the stand-ins around it are written here. APP_HTML names another copy of the
page (v2's, for the comparison in validation/scripts/mic_replay.py).
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from aron import engine as eng, hub, mic                              # noqa: E402
from aron.clock import FakeClock                                      # noqa: E402
from aron.outputs import propresenter                                 # noqa: E402

try:
    from py_mini_racer import MiniRacer
except ImportError:                                                   # pragma: no cover
    MiniRacer = None

STUBS = """
var NOW=1000, OUT=[], ticks=[];
var performance={now:()=>NOW};
var listening=false, caps={}, lastSpeechAt=0, diagOpen=false, yamState='ready', ppStream={checked:false};
var yamHist=[], YAM_HIST_MS=10000;            // YAMNet's last runs, for the voiceprint
function el(){ const c=new Set(), on={};
  return {on, checked:false, dataset:{}, style:{}, textContent:'', hidden:false,
    classList:{add:x=>c.add(x), remove:x=>c.delete(x), contains:x=>c.has(x), toggle:(x,v)=>{ v?c.add(x):c.delete(x); }},
    addEventListener(t,f){ on[t]=f; }, setAttribute(){}, querySelector(){ return {}; }, querySelectorAll(){ return []; }, blur(){}}; }
var modeInd=el(), micAutoBtn=el(), autoModeBox=el(), autoPrayerBox=el(), hearChip=el(), musicGateSel=el(), els={};
function keyHint(){ return ''; }                 // Keyboard shortcuts off, as the page starts
musicGateSel.value='tight';
function $(id){ return els[id]||(els[id]=el()); }
function jEvent(kind,data){ OUT.push([kind,data||{}]); }
function log(level,msg){ const m=/^Mic is on Manual and (music|communal prayer) is playing/.exec(msg);
  if(m) OUT.push(['nudge',{hears:m[1]==='music'?'music':'prayer'}]); }
function renderLights(){ renderHearChip(); }
function applyPipelineGate(){}
function saveSettings(){}
function projectClear(){}
function poolFetch(){ const p={then(){ return p; }, catch(){ return p; }, finally(){ return p; }}; return p; }
function setInterval(f){ ticks.push(f); }
function mdRenderDiag(){}
function pgRenderDiag(){}
function renderStageModels(){}
function micAsk(){ return false; }          // the server is not deciding here
function micGates(){ return false; }
function micOnChan(){ return false; }
function micReading(){}
function yamEmbedding(){ return null; }      // the embedding is the server's to judge
var mdRing=null, mdW=0, mdFilled=0, mdSinceRun=0, mdAcc=0, mdAccN=0, ms=0;
"""

CALLS = """
function mdWindow(m,s){ const drums=0, out={}; %MDTAIL% }
function pgReading(f,db){ %PGTAIL% }
var GATE={
  at(t){ NOW=t; },
  music(m,s){ mdWindow(m,s); },
  prayer(d,h,db){ pgReading(d===null?null:{depth:d,harm:h},db); },
  set(m,why){ operatorMode(m,why); },
  auto(){ micToAuto(); },
  manual(){ micToManual(); },
  gates(m,p){
    if(m!==autoMode){ autoModeBox.checked=m; autoModeBox.on.change(); }
    if(p!==autoPrayer){ autoPrayerBox.checked=p; autoPrayerBox.on.change(); } },
  start(){ %START%
    listening=true; renderLights(); },
  stop(){ listening=false; mdReset(); renderLights(); },
  state(){ return JSON.stringify({mode:serviceMode, by:modeByDetector===true?'music':modeByDetector||'operator', manual:micManual,
    gates:{music:autoMode,prayer:autoPrayer}, hears:musicHeard()?'music':(pg.score!=null&&pg.score<PG_ON)?'prayer':'',
    nudge:micAutoBtn.classList.contains('nudge'), held_back:modeInd.classList.contains('nudge'),
    score:mdScore, raw:mdRaw, since:[mdOnSince,mdOffSince,pg.onSince,pg.offN,pg.voiceN], pray:[pg.score,pg.fast,pg.clear,pg.back,pg.speaker]}); },
  did(){ const o=OUT; OUT=[]; return JSON.stringify(o); },
  run(steps){ return JSON.stringify(steps.map(([t,call,args])=>{ NOW=t; GATE[call](...args); return [JSON.parse(GATE.state()),JSON.parse(GATE.did())]; })); },
};
"""


# The operator page as it stood when it still decided for itself (validation/v2/README.md).
PAGE = os.path.join(ROOT, "validation", "v2", "index.html")


# What the server's Mic has fixed since the page stopped deciding, by issue: made in the page's
# code too, so the two still agree step by step. Each fix's moves are in
# validation/golden/mic/expected.json. Another copy of the page (APP_HTML) is taken as it is.
SINCE = {
    "220": [("setServiceMode('singing','music '+pct,true);",
             "setServiceMode('singing',sure?'music — '+MD_FAST_ON_N+' music windows':'music '+pct,true);")],
    "233": [("  pg.fast=sc(pg.hist.slice(-PG_FAST_N));",
             "  pg.fast=(l=>{ const g=l.filter(Boolean); if(g.length<Math.ceil(l.length/2)) return null;"
             " let h=0; for(const x of g) h+=x.harm; return h/g.length/0.5; })(pg.hist.slice(-PG_FAST_N));"),
            ("  pg.clear=one>PG_OFF;", "  pg.voice=one>PG_OFF; pg.clear=!!f && f.harm/0.5>PG_OFF;"),
            ("pg.voiceN=pg.clear&&!musicHeard()", "pg.voiceN=pg.voice&&!musicHeard()"),
            ("  pg.back=one>PG_BACK && lv.length>=PG_ROOM_N/2", "  pg.back=pg.clear && lv.length>=PG_ROOM_N/2")],
    # 2026-12-27: five windows in a row that dip like one voice's end a hold too, for a speaker whose pitch is never clean
    "one voice": [("  pg.levels.push(db);", "  pg.oneN=f&&f.depth/0.6>PG_OFF ? (pg.oneN||0)+1 : 0;\n  pg.levels.push(db);"),
                  ("(pg.back || pg.offN>=PG_OFF_N)){", "(pg.back || pg.offN>=PG_OFF_N || pg.oneN>=5)){"),
                  ("(pg.back?'speaker back':'prayer ended')", "(pg.back?'speaker back':pg.offN>=PG_OFF_N?'prayer ended':'one voice — 5 windows')")],
    # 2026-12-14: under Soniox's own segments (none, fast; the Router) the language spoken follows
    # the speaker too, as a translator's units move it, and with Auto off as well: each caption goes
    # by its words' language there (aron/pipeline/core.py _commit, Pipeline.soniox_cuts)
    "follow": [("  if(tg){ if(nvSealedSeq) holdUnit(nvSealedSeq,tg,nvSealed); return; }\n  if(!text) return;",
                "  if(tg){ if(nvSealedSeq) holdUnit(nvSealedSeq,tg,nvSealed); return; }\n"
                "  if(nvSealed){ const was=autoFlip; autoFlip=true; considerFlip(nvSealed,srcLangs,'segment'); autoFlip=was; }\n"
                "  if(!text) return;")],
}


def page_source(path=None):
    path = path or os.environ.get("APP_HTML")
    with open(path or PAGE, encoding="utf-8") as f:
        html = f.read()
    for was, now in [] if path else [p for ps in SINCE.values() for p in ps]:
        assert html.count(was) == 1, was
        html = html.replace(was, now)
    return html


def cut(html, start, end):
    a = html.index(start)
    return html[a:html.index(end, a)]


def lifted(html):
    """The Mic's whole code, from the modes to the Gate switches, and both detectors' verdicts."""
    return "\n".join([
        STUBS,
        cut(html, "const MODE_LABEL=", "// ---- model names and health"),
        cut(html, "// ---- prayer detector", "// ---- end of prayer detector"),
        cut(html, "const MD_ON=0.60", "let yamSession=null"),
        re.search(r"^let mdRaw=.*$", html, re.M).group(0),
        cut(html, "function mdReset(){", "// Decimate to YAM_SR"),
        cut(html, "function mdDecide(now){", "// The prayer detector's verdicts"),
        cut(html, "function pgDecide(now){", "function pgRenderDiag()"),
        calls(html, started(html)),
    ])


def started(html):
    """What Start does to the Mic, as the page's own lines do it."""
    start = cut(html, "async function startSonioxStream(){", "listening=true; setListenUI(true)")
    return "\n".join(re.findall(r"^\s*((?:mdReset\(\);|pgReset\(\);|micManual=false;|gatesInCharge\(\);)[^/\n]*)", start, re.M))


def calls(html, start):
    """GATE's calls, each window through the end of mdRun or pgWindow: what was measured, sent
    on and decided, as it stands there."""
    return CALLS.replace("%START%", start) \
        .replace("%MDTAIL%", cut(html, "const informative=Math.max(m,s)", "  }catch(err){\n    log('warn','music detector run failed")) \
        .replace("%PGTAIL%", cut(html, "pg.hist.push(f);", "}\n// ---- end of prayer detector"))


class PageMic:
    """The page's own deciders."""

    def __init__(self, path=None):
        self.js = MiniRacer()
        self.js.eval(lifted(page_source(path)) + ";undefined")

    def close(self):
        self.js.close()                    # left open, it can hang Python's exit

    def _do(self, t, call):
        self.js.eval(f"GATE.at({json.dumps(t)});GATE.{call};undefined")

    def music(self, t, m, s):
        self._do(t, f"music({json.dumps(m)},{json.dumps(s)})")

    def prayer(self, t, depth, harm, db):
        self._do(t, f"prayer({json.dumps(depth)},{json.dumps(harm)},{json.dumps(db)})")

    def set(self, t, mode, why="operator"):
        self._do(t, f"set({json.dumps(mode)},{json.dumps(why)})")

    def auto(self, t):
        self._do(t, "auto()")

    def manual(self, t):
        self._do(t, "manual()")

    def gates(self, t, music, prayer):
        self._do(t, f"gates({json.dumps(music)},{json.dumps(prayer)})")

    def start(self, t):
        self._do(t, "start()")

    def stop(self, t):
        self._do(t, "stop()")

    def decide_prayer(self, t, score, fast, off_n, clear, back):
        """The verdict alone, on these figures."""
        self.js.eval("Object.assign(pg,%s);undefined" % json.dumps({"score": score, "fast": fast, "offN": off_n, "voice": clear, "clear": clear, "back": back}))
        self.js.eval(f"NOW={t};pgDecide({t});undefined")

    def put(self, mode=None, by=None, last_at=None):
        for name, v in (("serviceMode", mode), ("modeByDetector", None if by is None else {"music": True, "operator": False}.get(by, by)),
                        ("lastModeAt", last_at)):
            if v is not None:
                self.js.eval(f"{name}={json.dumps(v)};undefined")

    def consts(self, names):
        page = {"GUARD_MS": "MD_GUARD_MS", "MIN_CONF": "YAM_MIN_CONF"}
        return json.loads(self.js.eval("JSON.stringify([%s])" % ",".join(page.get(n, n) for n in names.split())))

    def state(self):
        return json.loads(self.js.eval("GATE.state()"))

    def did(self):
        return self._did(json.loads(self.js.eval("GATE.did()")))

    @staticmethod
    def _did(got):
        out = []
        for kind, data in got:
            if kind == "mode":
                data["by"] = {"detector": "music", "prayer detector": "prayer"}.get(data["by"], data["by"])
            out.append((kind, data))
        return out

    def run(self, steps, chunk=400):
        """Every (t, call, args) in turn: yields (state, did) after each."""
        for i in range(0, len(steps), chunk):
            for state, did in json.loads(self.js.eval("GATE.run(%s)" % json.dumps(steps[i:i + chunk]))):
                yield state, self._did(did)


class ServerMic:
    """The port (aron/mic.py)."""

    def __init__(self):
        self.d = mic.Decider()

    def close(self):
        pass

    def music(self, t, m, s):
        self.d.hear_music(m, s, t)

    def prayer(self, t, depth, harm, db):
        self.d.hear_prayer(depth, harm, db, t)

    def set(self, t, mode, why="operator"):
        self.d.set(mode, why, t)

    def auto(self, t):
        self.d.to_auto(t)

    def manual(self, t):
        self.d.to_manual()

    def gates(self, t, music, prayer):
        self.d.set_gates(music, prayer, t)

    def start(self, t):
        self.d.start()

    def stop(self, t):
        self.d.stop()

    def decide_prayer(self, t, **figures):
        for k, v in {**figures, "voice": figures.get("clear", False)}.items():   # a clear window is a voice too
            setattr(self.d.prayer, k, v)
        self.d.decide_prayer(t)

    def put(self, **o):
        for k, v in o.items():
            setattr(self.d, k, v)

    def consts(self, names):
        return [getattr(mic, n) for n in names.split()]

    def state(self):
        d, p, m = self.d, self.d.prayer, self.d.music
        return {"mode": d.mode, "by": d.by, "manual": d.manual, "gates": dict(d.gates), "hears": d.hears(),
                "nudge": d.nudge, "held_back": d.held_back, "score": m.score, "raw": m.raw,
                "since": [m.on_since, m.off_since, p.on_since, p.off_n, p.voice_n],
                "pray": [p.score, p.fast, p.clear, p.back, p.speaker]}

    def did(self):
        out, self.d.did = self.d.did, []
        return out

    def run(self, steps):
        for t, call, args in steps:
            getattr(self, call)(t, *args)
            yield self.state(), self.did()


BOX = """
var calls=[], ticks=[], caps={}, listening=false, mode='speaking', now=0, lastSpeechAt=0, LIVE=true, HOLDS=false;
var performance={now:()=>now};
function translatingNow(){ return mode==='speaking'; }
function projectClear(){ calls.push('clear'); }
function done(v){ return {then(f){ const r=f(v); return r&&r.then?r:done(r); }, catch(){ return this; }, finally(f){ f(); return this; }}; }
function poolFetch(name,url,o){
  if(url==='/project/look') return done({ok:true, json:()=>({active:LIVE, look:'L'})});
  calls.push(JSON.parse(o.body).action);
  return done({ok:true, json:()=>done(HOLDS?{held:'look', look:'L'}:{ok:true})}); }
function log(){}
function setInterval(f){ ticks.push(f); }
"""


class PageBox:
    """The page's follow-the-Mic: from `let ppMicState` to the Mic button's comment."""

    def __init__(self):
        self.js = MiniRacer()
        self.js.eval(BOX + cut(page_source(), "let ppMicState=null;", "// The Mic button in the ribbon is the mode's face") + ";undefined")

    def close(self):
        self.js.close()

    def caps(self, quiet_s, look=False, follow=True):
        self.js.eval("caps=%s;undefined" % json.dumps({"propresenter_follow_mic": follow, "propresenter_quiet_s": quiet_s, "propresenter_look": look}))

    def set(self, **o):
        for k, v in o.items():
            name, v = {"now": ("now", v * 1000 if k == "now" else 0), "speech": ("lastSpeechAt", v * 1000 if k == "speech" else 0)}.get(k, (k, v))
            self.js.eval(f"{name}={json.dumps(v)};undefined")

    def mic(self):
        self.js.eval("ppFollowMic(listening&&translatingNow());undefined")

    def tick(self):
        self.js.eval("ticks.forEach(f=>f());undefined")

    def look(self, live):
        self.js.eval(f"LIVE={json.dumps(live)};ticks[0]();undefined")

    @property
    def holds(self):
        return self.js.eval("HOLDS")

    @holds.setter
    def holds(self, v):
        self.js.eval(f"HOLDS={json.dumps(v)};undefined")

    def calls(self):
        return json.loads(self.js.eval("JSON.stringify(calls)"))


class ServerBox:
    """The server's (aron/outputs/propresenter.py), on a fake clock, its workers run in place."""

    def __init__(self):
        self.o = {"listening": False, "mode": "speaking"}
        self.holds, self.got = False, []
        self.caps(10)

    def close(self):
        pass

    def caps(self, quiet_s, look=False):
        self.clock = FakeClock()
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s), log=lambda *a, **k: None)
        self.f = propresenter.Follow(self.e, self, lambda: (True, None), (lambda: (not self.holds, "L", None)) if look else None, quiet_s)
        self.f._looks = self

    def put(self, item):                                # the worker's queue
        if item == 1:
            return                                      # the Look's poll: look() answers it
        self.got.append("clear" if item is None else "show")
        if item is not None:
            self.f.show()
            self.drain()

    def drain(self):
        while self.e.step():
            pass

    def set(self, now=None, speech=None, **o):
        self.o.update(o)
        if now is not None:
            self.clock.t = float(now)
        if speech is not None:
            self.f._spoke = float(speech)

    def mic(self):
        self.f.mic({"page": "p" if self.o["listening"] else None, "mode": self.o["mode"]})
        self.drain()

    def tick(self):
        self.drain()

    def look(self, live):
        self.e.post("pp", what="look", look="L", live=live)
        self.drain()

    def calls(self):
        return self.got
