"""The audio stream's reconnecting (app/index.html): it tries until Soniox answers,
and a retry waiting its turn dies with Stop or a mute (#151, #169, #191). The code is
cut out of the page. Adapted from v3's tests: v2 has no server engine, and its status
line does not carry Soniox's own reason."""
import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    from py_mini_racer import MiniRacer
except ImportError:                                         # pragma: no cover
    MiniRacer = None


def source():
    with open(os.path.join(ROOT, "app", "index.html"), encoding="utf-8") as f:
        html = f.read()
    a = html.index("let sonioxRetries=0")
    return html[a:html.index("// ---- prayer detector (experimental)", a)]


HARNESS = """
var sockets=[], timers=[], tid=0, log_=[], light=['',''], msgs=[], now=0;
var performance={now:()=>now}, location={protocol:'http:',host:'x'};
var setTimeout=(fn,ms)=>{ timers.push({id:++tid,fn,ms}); return tid; };
var clearTimeout=id=>{ timers=timers.filter(t=>t.id!==id); };
function WebSocket(){ this.readyState=0; this.sent=[]; sockets.push(this); }
WebSocket.prototype.send=function(x){ this.sent.push(x); };
WebSocket.prototype.close=function(){ this.readyState=3; };
var listening=true, sonioxSuspended=false, sonioxWS=null, sonioxCtx={sampleRate:48000};
var statusEl={textContent:''}, sttAudioMs=0, sttAudioAt=0, sxBareWords=0, sxBareRun=0, sxDryAt=0;
var sentRing=[], sentRingMs=0, sxFinalEndMs=0, sxJoinSpace=false, sxTranslating=false, SX_ENDPOINT_MS=3000;
var preroll=[], prerollMs=0, prerollCapMs=3000, prerollArmed=false, PREROLL_MS=3000, langs=['en'];
function prerollReset(on){ preroll=[]; prerollMs=0; prerollCapMs=PREROLL_MS; prerollArmed=on; }
function sentRemember(){} function wetSocketLost(){} function sessionPair(){ return null; }
function sonioxTranslateWanted(){ return false; } function sttHints(){ return []; } function epAdjust(){ return 0; }
function epSensitivity(){ return 0; } function sxModel(){ return 'm'; } function selectedEars(){ return []; } function dirLabel(){ return ''; }
function log(l,m){ log_.push(m); } function setStreamLight(s,t){ light=[s,t]; }
function onSonioxMessage(e){ var j=JSON.parse(e.data); msgs.push(j); if(j.error) scheduleSonioxRetry(j.error); }
%s
function last(){ return sockets[sockets.length-1]; }
function open(){ last().readyState=1; last().onopen(); }
function say(o){ last().onmessage({data:JSON.stringify(o)}); }
function drop(){ last().onclose(); }
function fire(){ var t=timers.shift(); t.fn(); return t.ms; }
"""


@unittest.skipUnless(MiniRacer, "needs mini-racer (pip install -r requirements-dev.txt)")
class Retry(unittest.TestCase):
    def setUp(self):
        self.js = MiniRacer()
        self.addCleanup(self.js.close)
        self.js.eval(HARNESS % source().replace("let ", "var ").replace("const ", "var "))
        self.js.eval("connectSonioxSocket(); open(); say({tokens:[]}); undefined")

    def ev(self, code):
        return json.loads(self.js.eval("JSON.stringify(" + code + ")"))

    def test_it_never_gives_up_and_slows_to_every_five_seconds(self):
        got = self.ev("(()=>{ drop(); const a=[]; for(let i=0;i<40;i++){ a.push(fire()); drop(); } return a; })()")
        self.assertEqual(got[:5], [1000, 2000, 4000, 5000, 5000])
        self.assertEqual(set(got[4:]), {5000})
        self.assertLess(self.ev("log_.filter(m=>/reconnecting/.test(m)).length"), 10)

    def test_reaching_this_server_is_not_reaching_soniox(self):
        self.js.eval("drop(); fire(); open(); say({tap:1}); undefined")
        self.assertEqual(self.ev("light[0]"), "reconnecting")
        self.js.eval("say({error:'Soniox connect failed: timed out'}); undefined")
        self.assertEqual(self.ev("timers[0].ms"), 2000)       # still counting: no reset at onopen

    def test_back(self):
        self.js.eval("drop(); fire(); open(); say({tokens:[]}); undefined")
        self.assertEqual(self.ev("[light[0], sonioxRetries, statusEl.textContent]"), ["live", 0, ""])

    def test_one_stream_after_stop_and_start_during_a_retry(self):
        self.js.eval("drop(); listening=false; clearSonioxRetry(); listening=true; connectSonioxSocket(); undefined")
        self.assertEqual(self.ev("[sockets.length, timers.length]"), [2, 0])

    def test_a_mute_during_a_retry_stays_closed(self):
        self.js.eval("drop(); sonioxSuspended=true; fire(); undefined")
        self.assertEqual(self.ev("sockets.length"), 1)

    def test_a_setting_changed_in_a_mute_waits_for_its_end(self):
        """A stream opened in mid-song would caption the hymn (#191)."""
        self.js.eval("sonioxSuspended=true; sonioxWS.onclose=null; sonioxWS.close(); sonioxWS=null; restartSonioxSocket('ears changed'); undefined")
        self.assertEqual(self.ev("[sockets.length, sonioxWS]"), [1, None])
        self.js.eval("sonioxSuspended=false; connectSonioxSocket(); undefined")      # the mute ends
        self.assertEqual(self.ev("sockets.length"), 2)

    def test_a_socket_the_page_closed_is_no_error(self):
        self.js.eval("restartSonioxSocket('a setting'); sockets[0].onerror(); undefined")
        self.assertNotIn("Soniox stream socket error", self.ev("log_"))
        self.js.eval("last().onerror(); undefined")                   # its own, lost
        self.assertIn("Soniox stream socket error", self.ev("log_"))

    def test_a_second_failure_keeps_the_audio_of_the_wait(self):
        self.js.eval("sentRing=[{pcm:'old',ms:100,at:0,pos:0}]; drop(); preroll.push({pcm:'wait',ms:100,at:1});"
                     "prerollMs+=100; fire(); drop(); undefined")
        self.assertEqual(self.ev("preroll.map(f=>f.pcm)"), ["old", "wait"])


if __name__ == "__main__":
    unittest.main()
