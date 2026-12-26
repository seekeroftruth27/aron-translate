#!/usr/bin/env python3
"""OpenAI's answers over a WebSocket that stays open (its Responses API): the quick way for
translate_openai.py, which asks over HTTPS whenever this one cannot.

A socket carries one caption at a time. It is kept for the next only once OpenAI has said that the
answer is complete; after anything else (an error, silence, a caption given up) it is thrown away. So
no words of one caption are ever read as another's.

No caption waits for a socket to open: where none is free it goes over HTTPS, and one is opened for
the next. With several languages at once there are soon as many as they need.

CT_OPENAI_WS=0 turns this off (a network that lets no WebSocket through needs nothing: it is
noticed, and tried again a minute later).
"""
import json
import os
import sys
import threading
import time

from websockets.exceptions import WebSocketException
from websockets.protocol import State

import outbound

URL = "wss://api.openai.com/v1/responses"
OPEN_S = 10.0
FIRST_S = 2.5            # nothing by then, not even that it has begun: the line is dead, the caption goes over HTTPS
NEXT_S = 25.0            # between two messages after that, as over HTTPS
AGE_S = 50 * 60          # OpenAI ends a connection after 60 minutes
AGAIN_S = 60             # one that did not open is tried again this much later
MOST = 8                 # opening at once

_lock = threading.Lock()
_free = []               # (socket, when it opened); the one used last is at the end
_opening = 0
_not_before = 0.0


class Unanswered(Exception):
    """Not a word of the answer has come this way, and none will: ask over HTTPS."""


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
    global _opening, _not_before
    ws, why = None, ""
    try:
        ws = outbound.socket(URL, additional_headers={"Authorization": f"Bearer {key}"}, max_size=None,
                             open_timeout=OPEN_S, close_timeout=1)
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


def _borrow(spare=False):
    """One that is open and that no other caption is using, or None. spare: only where another stays free."""
    with _lock:
        now = time.monotonic()
        old = [x for x in _free if x[0].protocol.state is not State.OPEN or now - x[1] > AGE_S]
        _free[:] = [x for x in _free if x not in old]
        one = _free.pop() if len(_free) > (1 if spare else 0) else None
    for x in old:
        _drop(x)
    if one is None:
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
    one = _borrow(spare)
    if one is None:
        raise Unanswered("")
    ws, began, whole, wait = one[0], False, False, FIRST_S
    try:
        ws.send(json.dumps({"type": "response.create", **request}))
        while not whole:
            event = json.loads(ws.recv(timeout=wait))
            kind, wait = event.get("type"), NEXT_S
            if kind == "response.output_text.delta" and event.get("delta"):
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


def _why(event):
    said = event.get("error") or (event.get("response") or {}).get("error") or {}
    return (said.get("message") if isinstance(said, dict) else str(said)) or event.get("type") or "failed"
