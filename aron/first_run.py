"""Áron Lite's first start: a page that asks for the keys (app/first-run.html), before the server
is loaded.

The server's modules read the keys as they load (aron/config.py), so this comes first: with no
Soniox key the page is served where the operator's will be, to this computer alone. Each key is
tried with its service, written into .env and put in the environment; then Áron starts as it always
does, and the page opens it as soon as it answers. launcher.py and app/server.py call it, once they
have read .env. It imports nothing that reads the keys.
"""
import html
import os
import re
import threading
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.serving import make_server, WSGIRequestHandler

from aron import guard
import outbound
import requests

APP = Path(__file__).resolve().parent.parent / "app"
KEYS = {"SONIOX_API_KEY": ("Soniox", "https://api.soniox.com/v1/models"),
        "OPENAI_API_KEY": ("OpenAI", "https://api.openai.com/v1/models")}


def wanted():
    """Áron Lite (CT_LITE=1), and no Soniox key (or .env.example's words where it goes): it could hear
    nothing."""
    lite = (os.environ.get("CT_LITE") or "0").strip().lower() not in ("0", "false", "no", "off")
    key = os.environ.get("SONIOX_API_KEY") or ""
    return lite and (not key or key.startswith("your-"))


def trouble(name, key):
    """What is wrong with a key, for the page to say; "" when its service takes it, None when the
    service could not be asked."""
    who, url = KEYS[name]
    if not re.fullmatch(r"[\w.-]{8,400}", key, re.ASCII):
        return f"This is not a whole key. Copy it again from {who}."
    try:
        got = outbound.session().get(url, headers={"Authorization": "Bearer " + key}, timeout=10)
    except requests.RequestException:
        return None
    # OpenAI answers 401 to a good key as well, one that may use the models and not list them.
    wrong = got.status_code == 401 and "incorrect api key" in got.text.lower()
    return f"{who} does not accept this key. Copy it again, or make a new one there." if wrong else ""


def keep(path, example, keys):
    """The keys in the .env at `path`, each on its own line there; a new file is made from the example."""
    path = Path(path)
    text = next((p.read_text(encoding="utf-8-sig") for p in (path, Path(example)) if p.is_file()), "")
    for name, key in keys.items():
        text, found = re.subn(rf"^[ \t]*{name}[ \t]*=.*$", f"{name}={key}", text, count=1, flags=re.M)
        if not found:
            text += ("\n" if text and not text.endswith("\n") else "") + f"{name}={key}\n"
    part = path.with_name(path.name + ".part")
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(part, path)


class _Quiet(WSGIRequestHandler):
    def log_request(self, *args):
        pass


def pages(port, env_file, example, done):
    """The Flask app: the page, its script, and what takes the keys. done() once it has them."""
    app, gate = Flask("first_run", static_folder=None), guard.Guard()

    @app.before_request
    def here_only():
        h = request.headers
        status, why = gate.check(
            method=request.method, path=request.path, peer=request.remote_addr, host=h.get("Host"), port=port,
            origin=h.get("Origin"), fetch_site=h.get("Sec-Fetch-Site"), length=request.content_length,
            chunked="Transfer-Encoding" in h, forwarded="X-Forwarded-For" in h or "Forwarded" in h)
        return (jsonify(error="refused: " + why), status) if status else None

    @app.after_request
    def headers(resp):
        resp.headers.update(guard.headers(request.path))
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.get("/")
    def page():
        return (APP / "first-run.html").read_text(encoding="utf-8").replace("__ENV__", html.escape(str(env_file)))

    @app.get("/static/lite/first-run.js")
    def script():
        return send_from_directory(APP / "static" / "lite", "first-run.js", mimetype="text/javascript")

    @app.get("/instance")
    def instance():                                      # the launcher, started again: it opens this page
        return jsonify(app="aron", first_run=True, port=port, listening=False)

    @app.post("/keys")
    def take():
        """{SONIOX_API_KEY, OPENAI_API_KEY?, unchecked?} -> {ok, note?}, {errors: {name: why}} or
        {unasked: [service]}: not reached, and taken as it is if it comes again with `unchecked`."""
        a = request.get_json(silent=True)
        a = a if isinstance(a, dict) else {}
        keys = {n: a[n].strip().strip("\"'") for n in KEYS if isinstance(a.get(n), str) and a[n].strip()}
        errors = {n: why for n, why in ((n, trouble(n, k)) for n, k in keys.items()) if why != ""}
        if "SONIOX_API_KEY" not in keys:
            errors["SONIOX_API_KEY"] = "Áron needs this one."
        wrong = {n: why for n, why in errors.items() if why}
        if wrong:
            return jsonify(errors=wrong)
        if errors and not a.get("unchecked"):
            return jsonify(unasked=[KEYS[n][0] for n in errors])
        os.environ.update(keys)
        note = ""
        try:
            keep(env_file, example, keys)
        except OSError as exc:
            note = f"The keys could not be saved in {env_file} ({exc.strerror or exc}), so Áron will ask again the next time it is started."
        done()
        return jsonify(ok=True, note=note)

    return app


def ask(port, env_file, example, show):
    """Serve the page until it has the keys; show(url) opens the browser on it."""
    got = threading.Event()
    with make_server("127.0.0.1", port, pages(port, env_file, example, got.set), threaded=True,
                     request_handler=_Quiet) as server:
        url = f"http://localhost:{port}"
        print("=" * 60)
        print(f"Áron needs its keys. The page that asks for them: {url}")
        print("=" * 60, flush=True)
        threading.Thread(target=server.serve_forever, daemon=True, name="first run").start()
        threading.Thread(target=show, args=(url,), daemon=True, name="browser").start()
        while not got.wait(1):                           # a wait without an end takes no Ctrl+C on Windows
            pass
        got.clear()
        got.wait(.5)                                     # its answer is on its way to the page
        server.shutdown()
