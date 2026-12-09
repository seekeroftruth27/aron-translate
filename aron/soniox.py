"""Soniox's stream for one page's audio, kept on the server (V3-DESIGN.md §9). The page only
sends its audio; the engine opens and shuts the stream, and hears what Soniox says. Ported from
the page (validation/v2/index.html: onPcmFrame, applyPipelineGate, scheduleSonioxRetry, sxReconnectDry).

While it is shut, the newest HELD_MS of audio is kept, and the stream opened after a hold hears it
first: the opening words of a sentence the Mic was still muted for. While it is open, the newest
SENT_KEEP_MS it was sent is kept. A stream that fails is followed by one that first hears what the
failed one had not finalised. One asked to finalize and opened again first hears what came after
the request. No word is lost and none is heard twice.

Told to the engine, as the input "heard" {src, conn, ev, ...}:
    open {tap}                  a stream is open, and what was kept has gone to it; tap: its audio
    msg {msg, audio}            one of its messages; audio: (ms it has been sent, ms since the last went)
    ear {seq, name, text}       an ear's reading of a row
    lost {why, tries, wait_ms}  it failed, or never opened; another is tried after wait_ms
"""
import collections
import itertools
import json
import queue
import threading
import time

HELD_MS = 3000
SENT_KEEP_MS = 20000
RETRY_MS = (1000, 2000, 4000, 5000)          # then every 5 s, until it is back
_CONN = itertools.count(1)


class _Link:
    """One stream to Soniox."""

    def __init__(self, conn, sock, hears):
        self.conn, self.sock, self.hears = conn, sock, hears
        self.sent, self.sent_ms = collections.deque(), 0.0     # (pcm, ms, pos, at): what it was sent
        self.pos, self.at = 0.0, None            # ms it has been sent; when the last went (monotonic s)
        self.final_end = 0                       # where its newest final word ends, ms
        self.fin_pos = None                      # pos when it was asked to finalize
        self.live = False                        # what was kept has gone: audio goes straight to it
        self.closed = False                      # by us


class Source:
    """One page's audio. feed() is the page socket's thread's. open, shut, finalize, reopen, packet
    and end are the engine's, and never block it: the worker does what takes time."""

    def __init__(self, engine, connect, hears, rate, log=print, clock=time):
        """connect() -> a socket to Soniox, told its config already: send(text or bytes),
        recv(timeout) -> text, close(). hears(conn) -> what else hears that stream: `tap` (its
        audio's id), feed(pcm), said(msg), packet(seq, text, prev, send(raw)), close()."""
        self._engine, self._connect, self._hears, self._rate = engine, connect, hears, rate
        self._log, self._clock = log, clock
        self._lock = threading.Lock()
        self._jobs = queue.Queue()
        self._held, self._held_ms = collections.deque(), 0.0   # (pcm, ms, at): for the next stream
        self._cap = SENT_KEEP_MS                 # before the first stream, all of it there is
        self._link, self._want, self._ended, self.tries = None, False, False, 0
        self.taken_by = None                         # another page's stream took this one's place
        threading.Thread(target=self._work, daemon=True, name="soniox").start()

    # ---- the page's audio ------------------------------------------------------------
    def feed(self, pcm):
        if self._ended:
            return
        ms, at = len(pcm) / 2 * 1000 / self._rate, self._clock.monotonic()
        with self._lock:
            link = self._link
            if link is None or not link.live:
                self._keep(pcm, ms, at)
                return
            self._went(link, pcm, ms, at)
        self._send(link, pcm)

    def _keep(self, pcm, ms, at):
        self._held.append((pcm, ms, at))
        self._held_ms += ms
        while len(self._held) > 1 and self._held_ms - self._held[0][1] >= self._cap:
            self._held_ms -= self._held.popleft()[1]

    @staticmethod
    def _went(link, pcm, ms, at):
        link.sent.append((pcm, ms, link.pos, at))
        link.sent_ms += ms
        while len(link.sent) > 1 and link.sent_ms - link.sent[0][1] >= SENT_KEEP_MS:
            link.sent_ms -= link.sent.popleft()[1]
        link.pos += ms
        link.at = at

    @staticmethod
    def _send(link, pcm):
        try:
            link.sock.send(pcm)
        except Exception:                        # noqa: BLE001 -- its reader sees it gone
            pass
        link.hears.feed(pcm)

    # ---- the engine's ------------------------------------------------------------------
    def open(self):
        """Wanted open: now, and after any failure until shut."""
        self._want, self.tries = True, 0             # the last close was ours, not a fault
        self._jobs.put(("open",))

    def shut(self):
        """Held (or stopped): from now on the newest HELD_MS is kept for the reopen. A stream
        still being opened is shut as soon as it is."""
        self._want = False
        self._jobs.put(("shut",))

    def finalize(self):
        self._jobs.put(("finalize",))

    def reopen(self):
        """Soniox stopped punctuating: a new stream, which hears first what came after the
        finalize request."""
        self._jobs.put(("reopen",))

    def packet(self, seq, text, prev):
        """A row was sealed: the ears' readings of it are asked for."""
        self._jobs.put(("packet", seq, text, prev))

    def end(self):
        """The page's socket closed."""
        self._jobs.put(("end",))

    # ---- the worker --------------------------------------------------------------------------
    def _work(self):
        while not self._ended:
            job = self._jobs.get()
            try:
                getattr(self, "_" + job[0])(*job[1:])
            except Exception as exc:                 # noqa: BLE001 -- one job's; the stream goes on
                self._log(f"[soniox] ERROR: {type(exc).__name__}: {str(exc)[:160]}", flush=True)

    def _open(self):
        if self._link is not None or not self._want or self._ended:
            return
        conn = next(_CONN)
        hears = self._hears(conn)
        try:
            sock = self._connect()
        except Exception as exc:                     # noqa: BLE001 -- what Soniox or the network said
            hears.close()
            return self._failed(None, conn, f"connect failed: {str(exc)[:120]}")
        if not self._want or self._ended:            # shut while it was being opened
            hears.close()
            return _close(sock)
        link = _Link(conn, sock, hears)
        with self._lock:
            self._link = link
            for pcm, ms, at in self._held:           # back to back; what comes meanwhile waits
                self._went(link, pcm, ms, at)
                self._send(link, pcm)
            self._held.clear()
            self._held_ms, self._cap, link.live = 0.0, HELD_MS, True
        self._engine.post("heard", src=self, conn=conn, ev="open", tap=link.hears.tap)
        threading.Thread(target=self._read, args=(link,), daemon=True, name="soniox-read").start()

    def _read(self, link):
        why = "socket closed"
        try:
            while not link.closed:
                try:
                    raw = link.sock.recv(timeout=1)
                except TimeoutError:
                    continue
                try:
                    msg = json.loads(raw)
                except (TypeError, ValueError):
                    continue
                if not isinstance(msg, dict):
                    continue
                tokens = msg.get("tokens")
                with self._lock:
                    audio = None if link.at is None else (link.pos, (self._clock.monotonic() - link.at) * 1000)
                    for tk in tokens or ():
                        if tk.get("is_final") and tk.get("translation_status") != "translation" and \
                                tk.get("text") not in ("<end>", "<fin>") and (tk.get("end_ms") or 0) > link.final_end:
                            link.final_end = tk["end_ms"]
                if msg.get("error_code") or msg.get("error_message"):
                    why = str(msg.get("error_message") or msg.get("error_code"))[:160]
                elif isinstance(tokens, list):
                    self.tries = 0                   # Soniox answered: the count starts again
                link.hears.said(msg)
                if not link.closed:
                    self._engine.post("heard", src=self, conn=link.conn, ev="msg", msg=msg, audio=audio)
                if msg.get("finished") or msg.get("error_code"):
                    break
        except Exception:                            # noqa: BLE001 -- the socket closed under it
            pass
        self._jobs.put(("gone", link, why))

    def _gone(self, link, why):
        if link is not self._link:
            return                                   # closed by us already
        with self._lock:
            self._link = None
        link.closed = True
        _close(link.sock)
        link.hears.close()
        self._failed(link, link.conn, why)

    def _failed(self, link, conn, why):
        """It failed, or never opened. What it had not finalised goes to the next one; one that
        never opened leaves what is kept as it is, which has that and the wait since."""
        if link is not None:
            with self._lock:                         # and after it, what came since it was let go
                unheard = [(pcm, ms, at) for pcm, ms, pos, at in link.sent if pos >= link.final_end]
                self._held = collections.deque(unheard + list(self._held))
                self._held_ms = sum(x[1] for x in self._held)
                self._cap = max(HELD_MS, self._held_ms + 500)
        if not self._want or self._ended:
            return
        self.tries += 1
        wait = RETRY_MS[min(self.tries, len(RETRY_MS)) - 1]
        self._engine.post("heard", src=self, conn=conn, ev="lost", why=why, tries=self.tries, wait_ms=wait)
        t = threading.Timer(wait / 1000, lambda: self._jobs.put(("open",)))
        t.daemon = True
        t.start()

    def _shut(self):
        with self._lock:
            link, self._link = self._link, None
            self._held.clear()
            self._held_ms, self._cap = 0.0, HELD_MS
        if link is not None:
            _end(link)

    def _finalize(self):
        link = self._link
        if link is not None and link.live:
            with self._lock:
                link.fin_pos = link.pos
            try:
                link.sock.send(json.dumps({"type": "finalize"}))
            except Exception:                        # noqa: BLE001 -- its reader sees it gone
                pass

    def _reopen(self):
        with self._lock:
            link, self._link = self._link, None
            if link is not None:
                self._held = collections.deque((pcm, ms, at) for pcm, ms, pos, at in link.sent
                                               if pos >= (link.fin_pos or 0))
                self._held_ms = sum(x[1] for x in self._held)
                self._cap = max(HELD_MS, self._held_ms + 500)
        if link is not None:
            _end(link)
        self._open()

    def _packet(self, seq, text, prev):
        link = self._link
        if link is None or not link.live:
            return

        def said(raw):
            m = json.loads(raw)
            self._engine.post("heard", src=self, conn=link.conn, ev="ear", seq=m["id"], name=m["packet_ear"], text=m["text"])
        link.hears.packet(seq, text, prev, said)

    def _end(self):
        self._want, self._ended = False, True
        with self._lock:
            link, self._link = self._link, None
            self._held.clear()
        if link is not None:
            _end(link)


def _end(link):
    """Closed by us: Soniox is told the audio has ended, and nothing more of it is read."""
    link.closed = True
    try:
        link.sock.send("")
    except Exception:                                # noqa: BLE001 -- gone already
        pass
    _close(link.sock)
    link.hears.close()


def _close(sock):
    try:
        sock.close()
    except Exception:                                # noqa: BLE001 -- gone already
        pass
