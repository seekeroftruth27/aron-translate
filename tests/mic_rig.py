"""The Mic end to end in one process, on a fake clock: the real channel.js and the page's
own Mic module (app/static/operator/mic.js) in the embedded engine, the real engine, hub and aron/mic.py,
and between them a link that can be cut, a server that can be restarted and one that can
stall."""
import json
import os
import re

from mic_page import CALLS, ROOT, STUBS, MiniRacer, cut, started
from aron import engine as eng, hub, mic, protocol, settings
from aron.clock import FakeClock

JS = """
var globalThis=this, timers=[], tid=0, socks=[], WIRE=[], SAID=[];
function setTimeout(f,ms){ timers.push({id:++tid,f,at:NOW+(ms||0),n:tid}); return tid; }
function clearTimeout(id){ timers=timers.filter(t=>t.id!==id); }
function WS(){ this.open=false; socks.push(this); }
WS.prototype.send=function(t){ WIRE.push(t); };
WS.prototype.close=function(){ this.closed=true; };
var setApplying=false, MODE_WAS='speaking', MODES_N=0;
function saveSettings(){
  chan.cmd('settings.set',{changes:{autoMode,autoPrayer}}).catch(()=>{});
}
function log(level,msg){ SAID.push([level,msg]); const m=/^Mic is on Manual and (music|communal prayer) is playing/.exec(msg);
  if(m) OUT.push(['nudge',{hears:m[1]==='music'?'music':'prayer'}]); }
"""
RIG = """
var RIG={
  tick(ms){ const end=NOW+ms; for(;;){ timers.sort((a,b)=>a.at-b.at||a.n-b.n); const t=timers[0]; if(!t||t.at>end) break;
      timers.shift(); NOW=Math.max(NOW,t.at); t.f(); } NOW=end; },
  due(){ return timers.length?Math.max(0,Math.min(...timers.map(t=>t.at))-NOW):-1; },
  wire(){ const w=WIRE; WIRE=[]; return JSON.stringify(w); },
  waiting(){ const s=socks[socks.length-1]; return !!(s && chan.ws===s && !s.open); },
  accept(){ const s=socks[socks.length-1]; s.open=true; s.onopen&&s.onopen(); },
  drop(){ const s=socks[socks.length-1]; if(s&&chan.ws===s&&s.onclose) s.onclose(); },
  say(list){ const s=socks[socks.length-1]; for(const t of list) if(chan.ws===s && s.onmessage) s.onmessage({data:t}); },
  listen(on){ if(on){ %START% listening=true; renderLights(); micListen(true); }
              else{ listening=false; micListen(false); mdReset(); renderLights(); } },
  click(){ modeInd.on.click(); }, chip(){ micAutoBtn.on.click(); },
  key(k){ if(k==='1') operatorMode('speaking','key'); else if(k==='2') operatorMode('singing','key'); else micToAuto(); },
  now(){ return JSON.stringify({mode:serviceMode, by:modeByDetector===true?'music':modeByDetector||'operator', manual:micManual, held:micHeldHere(),
     listening, live:chan.live, on:micOnChan(), own:micOwn, wait:micWait, telling:micTelling, nudge:micAutoBtn.classList.contains('nudge'),
     held_back:modeInd.classList.contains('nudge'), chip:hearChip.textContent, dot:micDeaf(), gates:{music:autoMode,prayer:autoPrayer}}); },
};
"""


def module(*path):
    """One of the page's ES modules as a plain script: without its imports, which the stand-ins
    here and the other modules loaded beside it provide, and without `export`."""
    with open(os.path.join(ROOT, "app", "static", *path), encoding="utf-8") as f:
        src = f.read()
    src = re.sub(r"^import \{[^}]*\} from '[^']+';\n", "", src, flags=re.M)
    return re.sub(r"^export ", "", src, flags=re.M)


def source():
    channel, sensors = module("shared", "channel.js"), module("operator", "sensors.js")
    stubs = STUBS.replace("function micAsk(){ return false; }          // the server is not deciding here\n", "") \
        .replace("function micGates(){ return false; }\n", "").replace("function micOnChan(){ return false; }\n", "") \
        .replace("function micReading(){}\n", "")
    assert not any(x in stubs for x in ("micAsk", "micGates", "micOnChan", "micReading"))
    return "\n".join([
        stubs, JS, channel,
        "var chan=new Channel({url:'ws://x',topics:['status','settings','mic','log'],client:CLIENT,WebSocket:WS,setTimeout,clearTimeout});",
        module("operator", "mic.js"),
        # how often the Mic the page shows moved
        "const renderModeUI0=renderModeUI; renderModeUI=function(){ if(serviceMode!==MODE_WAS){ MODE_WAS=serviceMode; MODES_N++; } renderModeUI0(); };",
        cut(sensors, "// ---- prayer detector", "// ---- end of prayer detector"),
        re.search(r"^const YAM_MIN_CONF=.*$", sensors, re.M).group(0),
        "let mdFeat=null;",
        cut(sensors, "function mdReset(){", "// Decimate to YAM_SR"),
        CALLS.replace("%START%", "")         # each window through the end of mdRun or pgWindow, which send it on
        .replace("%MDTAIL%", cut(sensors, "const informative=Math.max(m,s)", "  }catch(err){\n    log('warn','music detector run failed"))
        .replace("%PGTAIL%", cut(sensors, "  pg.feat=f;\n  micReading('prayer'", "}\n// ---- end of prayer detector")),
        RIG.replace("%START%", started(module("operator", "listen.js")))])


class Page:
    """One operator window."""

    def __init__(self, rig, name="A"):
        self.rig, self.name, self.client, self.up = rig, name, None, True
        self.js = MiniRacer()
        self.js.eval("var CLIENT=%s;" % json.dumps(name) + source() + ";undefined")
        self.js.eval("NOW=%s; chan.open(); renderModeUI(); undefined" % json.dumps(1000.0))

    def do(self, code):
        self.js.eval(code + ";undefined")

    def now(self):
        return json.loads(self.js.eval("RIG.now()"))

    def events(self):
        """What the page put in the record since it was last asked: [(kind, data)]."""
        return [(k, d) for k, d in json.loads(self.js.eval("GATE.did()"))]

    def cut_link(self):
        if self.client is not None:
            self.rig.e.post("bye", client=self.client)
            self.client.close()
        self.client, self.up = None, False
        self.do("RIG.drop()")

    def close(self):
        self.js.close()


class Rig:
    def __init__(self, **kw):
        self.kw, self.clock, self.pages, self.kept = kw, FakeClock(), [], []
        self.saved = {"at": 0, "settings": {}, "keys": {}}
        self.restart()

    def restart(self):
        """Restart with the last saved settings and no live detector state."""
        for p in self.pages:
            p.client = None
            p.do("RIG.drop()")
        self.e = eng.Engine(self.clock, lambda s: hub.Hub(self.clock, s, "9"), log=lambda *a, **k: self.kept.append(a[0]))
        def save(values):
            self.saved = values

        def gates(values):
            return values.get("autoMode", False), values.get("autoPrayer", False)

        self.settings = settings.Settings(self.e, self.saved, save)
        self.mic = mic.Mic(self.e, gates=gates(self.settings.values), **self.kw)
        self.settings.watchers.append(lambda v: self.mic.set_gates(*gates(v)))
        self.stalled = False

    def page(self, name="A"):
        p = Page(self, name)
        p.do("NOW=%s" % json.dumps(1000.0 + self.clock.t * 1000))
        self.pages.append(p)
        self.pump()
        return p

    def drain(self):
        if not self.stalled:
            while self.e.step():
                pass

    def pump(self, rounds=40):
        """Everything that can move, moves; no time passes (but for timers already due)."""
        for _ in range(rounds):
            busy = False
            for p in self.pages:
                if p.up and p.js.eval("RIG.waiting()"):
                    p.do("RIG.accept()")
                    busy = True
                for text in json.loads(p.js.eval("RIG.wire()")):
                    if not p.up:
                        continue
                    m = protocol.parse(text)
                    t = m.pop("type")
                    if t == "hello":
                        p.client = hub.Client("operator")
                        self.e.post("hello", client=p.client, hello=m)
                    elif t in ("cmd", "sensor") and p.client is not None:
                        self.e.post(t, client=p.client, **m)
                    busy = True
                self.drain()
                if p.client is not None:
                    out = []
                    try:
                        while (text := p.client.take(0)) is not None:
                            out.append(text)
                    except EOFError:
                        pass
                    if out:
                        p.js.eval("RIG.say(%s);undefined" % json.dumps(out))
                        busy = True
                if p.js.eval("RIG.due()") == 0:
                    p.do("RIG.tick(0)")
                    busy = True
            if not busy:
                return
        raise AssertionError("it does not come to rest")

    def wait(self, s):
        """Time passes, a quarter of a second at a time."""
        left = s
        while left > 1e-9:
            d = min(0.25, left)
            left -= d
            self.clock.advance(d)
            for p in self.pages:
                p.do("RIG.tick(%s)" % json.dumps(d * 1000))
            self.drain()
            self.pump()

    def close(self):
        for p in self.pages:
            p.close()
