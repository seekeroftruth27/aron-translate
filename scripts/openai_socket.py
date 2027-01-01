#!/usr/bin/env python3
"""OpenAI's answers over a WebSocket that stays open (its Responses API): the quick way for
translate_openai.py, which asks over HTTPS whenever this one cannot.

A socket carries one caption at a time. It is kept for the next only once OpenAI has said that the
answer is complete; after anything else (an error, silence, a caption given up) it is thrown away. So
no words of one caption are ever read as another's.

No caption waits for a socket to open: one more is open than are in use, and where none is free it
goes over HTTPS. With several languages at once there are soon as many as they need.

Is a connection well? Each is asked every few seconds with a ping, and closed when it does not answer. A
caption takes a ping along: with no sign of life in ALIVE_S, and twice what the last ping took, it is asked on
the next connection. (On an uplink that is full a ping takes a second and more, and all is well.) So what comes
late is late at OpenAI: of 500 captions 7 took over 1.4 s, OpenAI had begun on each within 0.24 s and the pings
meanwhile came back in 0.01 (2026-12-28). Which it was is told (on_late).

CT_OPENAI_WS=0 turns this off (a network that lets no WebSocket through needs nothing: it is
noticed, and tried again a minute later).
"""
import json
import logging
import os
import sys
import threading
import time

from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.protocol import State

import outbound

URL = "wss://api.openai.com/v1/responses"
OPEN_S = 10.0
PING_S, PONG_S = 5, 5    # so often it is asked whether it is there, and so long it has to say so
ALIVE_S = 0.7            # nothing by then, not even the ping: the connection is dead (a pong takes 0.2 s from anywhere, a lost packet 0.3 more)
FIRST_S = 2.5            # nothing by then, not even that it has begun: OpenAI does not answer, the caption goes over HTTPS
NEXT_S = 25.0            # between two messages after that, as over HTTPS
AGE_S = 50 * 60          # OpenAI ends a connection after 60 minutes
AGAIN_S = 60             # one that did not open is tried again this much later
MOST = 8                 # opening at once
SPARE = 1                # free beside those in use
LATE_S = 1.5             # a first word later than this is told
on_late = None           # on_late(model, what happened): any thread

_quiet = logging.getLogger("openai_socket")      # what the library prints of a connection it gave up is told in our words (_borrow)
_quiet.addHandler(logging.NullHandler())
_quiet.propagate = False
_lock = threading.Lock()
_free = []               # (socket, when it opened); the one used last is at the end
_opening = 0
_not_before = 0.0
_ping = 0.0              # what the newest ping took, on whichever connection: the line's own time


class Unanswered(Exception):
    """Not a word of the answer has come this way, and none will: ask over HTTPS."""


class _Dead(Exception):
    """This connection gives no sign of life: ask on another."""


def prepare():
    """Open one for a caption to come, on a thread of its own."""
    global _opening
    key = os.environ.get("OPENAI_API_KEY")
    with _lock:
        if not key or os.environ.get("CT_OPENAI_WS") == "0" or _opening >= MOST or time.monotonic() < _not_before:
            return
        _opening += 1
    threading.Thread(target=_open, args=(key,), daemon=True).start()


def _open(key):
    global _opening, _not_before, _ping
    ws, why = None, ""
    try:
        ws = outbound.socket(URL, additional_headers={"Authorization": f"Bearer {key}"}, max_size=None,
                             open_timeout=OPEN_S, close_timeout=1, ping_interval=PING_S, ping_timeout=PONG_S, logger=_quiet)
    except Exception as exc:                             # noqa: BLE001 -- whatever it is, HTTPS still works
        why = f"{type(exc).__name__}: {exc}"[:200]
    with _lock:
        _opening -= 1
        if ws is not None:
            _free.append((ws, time.monotonic()))
        else:
            _not_before = time.monotonic() + AGAIN_S
    if ws is None:
        print(f"[openai] no WebSocket ({why}): captions go over HTTPS, tried again in {AGAIN_S} s", file=sys.stderr)
        return
    try:
        at = time.monotonic()
        if ws.ping().wait(PONG_S):
            _ping = time.monotonic() - at
    except ConnectionClosed:                             # _borrow finds it so
        pass


def _borrow(spare=False):
    """One that is open and that no other caption is using, or None. spare: only where another stays free."""
    with _lock:
        now = time.monotonic()
        old = [x for x in _free if x[0].protocol.state is not State.OPEN or now - x[1] > AGE_S]
        _free[:] = [x for x in _free if x not in old]
        one = _free.pop() if len(_free) > (1 if spare else 0) else None
        few = one is None or len(_free) + _opening < SPARE
    for x in old:
        if x[0].protocol.state is not State.OPEN:
            tell({}, f"a free connection was closed ({getattr(x[0].protocol, 'close_exc', None) or 'no reason given'}): another is opened")
        _drop(x)
    if few:
        prepare()
    return one


def _keep(one):
    if time.monotonic() - one[1] > AGE_S:
        _drop(one)
        prepare()
        return
    with _lock:
        _free.append(one)


def _drop(one):
    threading.Thread(target=one[0].close, daemon=True).start()       # closing waits for the other side


def stream(request, ended, spare=False):
    """Ask, and yield the answer's words as they come. request: a Responses API request; ended(response)
    is called with what OpenAI says of the whole answer (its usage). spare: no caption waits for this
    answer, so it never takes the only one free. Unanswered: see there."""
    why, until = "", time.monotonic() + FIRST_S
    for _ in range(2):
        one = _borrow(spare) if time.monotonic() < until else None
        if one is None:
            break
        try:
            yield from _ask(one, request, ended, until)
            return
        except _Dead as exc:
            why = str(exc)
            tell(request, f"{why}: asked on another")
    raise Unanswered(why)


def _ask(one, request, ended, until):
    ws, began, whole, at, there = one[0], False, False, time.monotonic(), None
    try:
        try:
            ws.send(json.dumps({"type": "response.create", **request}))
            message = _sign(ws, ws.ping(), until)
        except ConnectionClosed as exc:
            raise _Dead("the connection was closed") from exc
        while not whole:
            event = json.loads(message or ws.recv(timeout=NEXT_S))
            kind, message = event.get("type"), None
            if there is None:                            # 0.0 is an answer too: on Windows the clock moves in steps of 16 ms
                there = time.monotonic() - at
            if kind == "response.output_text.delta" and event.get("delta"):
                if not began and time.monotonic() - at > LATE_S:
                    tell(request, f"the first word came after {time.monotonic() - at:.1f} s. OpenAI had begun after {there:.1f} s, "
                                  f"and the connection was well (a ping took {1000 * ws.latency:.0f} ms)")
                began = True
                yield event["delta"]
            elif kind in ("response.completed", "response.incomplete"):
                whole = True
                ended(event.get("response") or {})
            elif kind in ("response.failed", "error"):
                raise RuntimeError(_why(event))
    except (RuntimeError, ValueError, OSError, WebSocketException) as exc:      # OSError: a TimeoutError is one
        why = str(exc) or type(exc).__name__
        if began:                                        # its first words are on the wall: not asked again from the start
            raise RuntimeError(f"OpenAI API: {why}") from exc
        raise Unanswered(why) from exc
    finally:
        (_keep if whole else _drop)(one)


def _sign(ws, pong, until):
    """The first message on a connection that a request and a ping went out on just now."""
    global _ping
    wait = max(0, min(ALIVE_S + 2 * max(_ping, ws.latency), until - time.monotonic()))
    try:
        message = ws.recv(timeout=wait)
    except TimeoutError:
        if not pong.is_set():
            _ping = max(_ping, wait)                     # so long at the least: if it is the line that is slow, the next one has the time
            raise _Dead(f"no sign of life on the connection in {wait:.1f} s") from None
        _ping = ws.latency
        return ws.recv(timeout=max(0, until - time.monotonic()))
    if pong.is_set():
        _ping = ws.latency
    return message


def tell(request, what):
    """A caption came late, or another way than it should: on the console, and in the session record."""
    model = request.get("model") or "OpenAI"
    print(f"[openai] {model}: {what}", file=sys.stderr)
    if on_late:
        on_late(model, what)


def _why(event):
    said = event.get("error") or (event.get("response") or {}).get("error") or {}
    return (said.get("message") if isinstance(said, dict) else str(said)) or event.get("type") or "failed"
