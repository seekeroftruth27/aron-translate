"""Screenshots for the quick start guide (QUICKSTART.pdf at the repo root).

Drives a headless Edge over the DevTools protocol against a running server of the
full version (CT_LITE=0; default http://localhost:5001), in light mode with demo caption rows, and
saves PNGs beside this script. Then build.sh renders quick-start.html to the PDF.

    python docs/quickstart/shoot.py [http://localhost:5001 [overview.png ...]]

Pictures named after the address are the only ones taken. QS_BROWSER: another browser than Edge.
QS_FONT: a font installed here in place of Segoe UI, on a computer that has none.
"""
import base64, json, os, subprocess, sys, tempfile, time, urllib.request

from websockets.sync.client import connect

EDGE = os.environ.get("QS_BROWSER") or r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5001"
ONLY = sys.argv[2:]
PORT = 9333

ROWS = [
    ["Și Dumnezeu a zis: Să fie lumină! Și a fost lumină.", "And God said, “Let there be light,” and there was light."],
    ["Fraților, Domnul este păstorul meu, nu voi duce lipsă de nimic.", "Brothers and sisters, the Lord is my shepherd; I shall not want."],
]

BASE = r"""
(async () => {
  await new Promise(r => setTimeout(r, 2500));
  if (aron.health) aron.health.issues().forEach(i => aron.health.clearLocal(i.key));    // a key or network missing here is no part of the guide
  if (document.documentElement.dataset.theme !== 'light') document.getElementById('themeToggle').click();
  aron.languages.takeDirection({direction:'ro',listening:true,bands:['en']});
  // Rows as the server sends them (static/operator/transcript.js).
  aron.transcript.engView({from: 1, rows: ROWS.map(([ro, en], i) => ({n: i + 1, seq: i + 1, src: ro, src_lang: 'ro', lang: 'en', tgt: en}))});
  return 'ok';
})()
""".replace("ROWS", json.dumps(ROWS, ensure_ascii=False))

OPEN = r"""
(() => { if (document.getElementById('settings').hidden) document.getElementById('setBtn').click();
  return 'open'; })()
"""

# Speak on, so the Voice tab and its chip read as in use.
SPEAK = r"""
(() => { if (!document.getElementById('tts').checked) document.getElementById('speakBtn').click(); return 'speak'; })()
"""

# Where the overview's numbered pins go: each target's centre as a percentage
# of the overview shot (OVERVIEW below), printed for quick-start.html.
PINS = r"""
(() => { const [X, Y, W, H] = OVERVIEW; const at = s => { const b = document.querySelector(s).getBoundingClientRect();
    return [s, +((b.x + b.width / 2 - X) / W * 100).toFixed(1), +((b.y + b.height / 2 - Y) / H * 100).toFixed(1)]; };
  return ['#listen', '#langBtn', '#modeInd', '#speakBtn', '#project', '#clearWall', '#setBtn', '.lights',
          '#costBox', '#aboutBtn', '#dlBtn', '#helpBtn', '#srcHead', '#laneName', '.tag'].map(at); })()
"""

TICK = r"""
(() => {
  const model = document.getElementById('model'), router = document.getElementById('routerBox');
  model.value = 'gpt-6.1-terra-fast'; model.dispatchEvent(new Event('change'));
  router.checked = true; router.dispatchEvent(new Event('change'));
  return 'ticked';
})()
"""

# The projector's window is open, as far as the page knows: its glyph is lit.
LIT = r"""
(() => { aron.lights.takePipe({projectors: 1, screens: {0: 1}, web: null}); return 'lit'; })()
"""

# Three languages, two projectors and two outputs, for the tables of where each language goes.
PLACES = r"""
(async () => { const wait = () => new Promise(r => setTimeout(r, 400)), P = aron.places;
  aron.caps.caps.port = 5000;
  aron.devices.takeOutputs([['default', 'Default - Speakers (Realtek Audio)'], ['a', 'Speakers (Realtek Audio)'], ['b', 'Headphones (USB Audio)']]
    .map(([deviceId, label]) => ({deviceId, label})));
  aron.languages.setLangs(['en', 'ro', 'es']); await wait();
  document.querySelector('#wallTable .port.add').click(); await wait();
  const s = document.querySelector('#outTable select[data-at=es]'); s.value = '=Headphones (USB Audio)'; s.dispatchEvent(new Event('change')); await wait();
  aron.lights.takePipe({projectors: 2, screens: {0: 1, 1: 1}, web: null}); P.renderPlaces();
  return JSON.stringify([P.projectors, P.speakers]); })()
"""

EAR = r"""
(() => { const ear = [...document.getElementById('earsBox').querySelectorAll('input')].find(i => i.value === 'gemini-live');
  if (ear && !ear.checked) { ear.checked = true; ear.dispatchEvent(new Event('change')); } return 'ear'; })()
"""


FONT = os.environ.get("QS_FONT") and ("document.head.append(Object.assign(document.createElement('style'),"
                                      "{textContent:%s})), 'font'" % json.dumps("body, button, select, input { font-family:'%s', sans-serif !important; }"
                                                                                % os.environ["QS_FONT"]))


def post(path, body):
    req = urllib.request.Request(URL + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    urllib.request.urlopen(req).read()


def main():
    prof = tempfile.mkdtemp(prefix="qs_edge_")
    edge = subprocess.Popen([EDGE, "--headless=new", f"--remote-debugging-port={PORT}",
                             f"--user-data-dir={prof}", "--hide-scrollbars", "about:blank"])
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
                break
            except OSError:
                time.sleep(0.2)
        ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        with connect(ws_url, max_size=None) as ws:
            n = [0]

            def cdp(method, **params):
                n[0] += 1
                ws.send(json.dumps({"id": n[0], "method": method, "params": params}))
                while True:
                    m = json.loads(ws.recv())
                    if m.get("id") == n[0]:
                        if "error" in m:
                            raise RuntimeError(m["error"])
                        return m.get("result", {})

            def js(expr):
                return cdp("Runtime.evaluate", expression=expr, awaitPromise=True,
                           returnByValue=True)["result"].get("value")

            def rect(sel):
                return js(f"(()=>{{const b=document.querySelector({json.dumps(sel)}).getBoundingClientRect();"
                          f"return [b.x,b.y,b.width,b.height]}})()")

            def shot(name, x, y, w, h):
                if ONLY and name not in ONLY:
                    return
                d = cdp("Page.captureScreenshot", format="png",
                        clip={"x": x, "y": y, "width": w, "height": h, "scale": 1})
                open(os.path.join(HERE, name), "wb").write(base64.b64decode(d["data"]))
                print("saved", name)

            def crop(name, sel, pad=6):
                js(f"document.querySelector({json.dumps(sel)}).scrollIntoView({{block:'start'}})")
                time.sleep(0.3)
                x, y, w, h = rect(sel)
                shot(name, x - pad, y - pad, w + 2 * pad, h + 2 * pad)

            def tab(name, tab_, last=None):
                """One tab of Settings, down to its row `last`."""
                js(f"document.getElementById('tab-{tab_}').click()")
                time.sleep(0.3)
                x, y, w, h = rect(f"#sec-{tab_}")
                if last:
                    _, y1, _, h1 = rect(last)
                    h = y1 + h1 + 16 - y
                shot(name, x, y, w, h)

            # Tall, so a whole tab of Settings fits on screen.
            cdp("Emulation.setDeviceMetricsOverride", width=1440, height=1800, deviceScaleFactor=2, mobile=False)
            cdp("Page.enable")
            cdp("Page.navigate", url=URL)
            time.sleep(4)
            if FONT:
                print(js(FONT))
            print(js(BASE))
            print(js(SPEAK))
            time.sleep(1)
            print(js(LIT))
            # First look, Settings closed: the chips, the ribbon and the transcript.
            overview = [80, 8, 1280, 470]
            shot("overview.png", *overview)
            print(json.dumps(js("const OVERVIEW=" + json.dumps(overview) + ";" + PINS)))
            crop("cost.png", "#costBox", 4)
            print(js(OPEN)); time.sleep(0.8)
            print(js(EAR)); time.sleep(0.5)
            tab("listen.png", "stt")                    # before the router greys Pace out
            print(js(PLACES))
            tab("wall.png", "wall")
            tab("voice.png", "voice", "#cloneWrap")     # its voiceprints and its recording are not in the guide's words
            print(js(TICK)); time.sleep(0.8)
            tab("translate.png", "llm")

            # The projector window, fed two finished captions through /caption.
            post("/caption", {"action": "clear"})
            for i, (_, en) in enumerate(ROWS):
                post("/caption", {"id": 9100 + i, "text": en, "done": True})
            cdp("Emulation.setDeviceMetricsOverride", width=1280, height=400, deviceScaleFactor=2, mobile=False)
            cdp("Page.navigate", url=URL + "/projector")
            time.sleep(9)
            shot("projector.png", 0, 0, 1280, 400)
            post("/caption", {"action": "clear"})
    finally:
        edge.terminate()


if __name__ == "__main__":
    main()
