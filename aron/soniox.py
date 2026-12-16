"""Soniox's stream for one page's audio, kept on the server (V3-DESIGN.md §9). The page only
sends its audio; the engine opens and shuts the stream, and hears what Soniox says.

The page's audio is one tape (Tape): the newest TAPE_MS of it, each frame with its place, the ms
of audio since the page's first frame. Every stream reads from it: the first, the one after a
failure or a restart, and each language's own. The page's next socket goes on with the tape of
its last (follow). A stream begins where the engine says (`since`): just before the first word it
took for no caption (aron/pipeline/stream.py). What was heard from there on the engine has
forgotten, and the new stream hears it again. So no word is lost between two streams, and none
is said twice, whatever made the stream change. (Until 2026-12-15 each stream kept its own last
seconds, and a language or a setting changed mid-sentence lost the sentence.)

What is said while the Mic is muted is never heard, by any stream, but for the last HELD_MS
before it came back: the opening words of a sentence it was still muted for.

Other settings for Soniox come on the same socket. The engine has every stream opened anew for them
(tune, then reopen), in the gap after a sentence: Soniox works through what it hears again hardly
faster than it was said (aron/transcript.py _page_said).

With three languages or more under "none, fast" or the Router, each language Soniox writes has a
stream of its own (aron/pipeline/sxlane.py): a source of its own, made by this one (set_lanes), on
the same tape, opened and shut with it, and ended with it. It has a `lane` (its language) and a
`main` (this one); it begins, finalizes and reopens by itself.

Told to the engine, as the input "heard" {src, conn, ev, ...}:
    open {tap, base}            a stream is open; tap: its audio; base: the place of its first frame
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
TAPE_MS = 20000                              # the longest outage nothing is lost in
RETRY_MS = (250, 1000, 2000, 4000, 5000)     # then every 5 s, until it is back
_CONN = itertools.count(1)


class Tape:
    """The newest of a page's audio, for every stream that hears it. Its lock is held by whoever
    calls add, after and went."""

    def __init__(self):
        self.lock = threading.Lock()
        self.frames, self.ms, self.end = collections.deque(), 0.0, 0.0     # (pcm, ms, at, place); at: monotonic s
        self.muted, self.floor = False, 0.0      # nothing before `floor` is heard any more

    def add(self, pcm, ms, at):
        frame = (pcm, ms, at, self.end)
        self.frames.append(frame)
        self.ms, self.end = self.ms + ms, self.end + ms
        while len(self.frames) > 1 and self.ms - self.frames[0][1] >= TAPE_MS:
            self.ms -= self.frames.popleft()[1]
        return frame

    def after(self, place):
        """The frames from a place on, to the nearest."""
        return [f for f in self.frames if f[3] > place - f[1] / 2]

    def mute(self):
        with self.lock:
            if not self.muted:
                self.muted, self.floor = True, self.end

    def unmute(self):
        with self.lock:
            if self.muted:
                self.muted, self.floor = False, max(self.floor, self.end - HELD_MS)

    def follow(self, old, same_rate=True):
        """The page's last socket's comes before what this one has had."""
        with old.lock:
            frames, end, muted, floor = list(old.frames) if same_rate else [], old.end, old.muted, old.floor
        with self.lock:
            self.frames = collections.deque(frames + [(pcm, ms, at, place + end) for pcm, ms, at, place in self.frames])
            self.ms, self.end, self.muted, self.floor = sum(f[1] for f in self.frames), self.end + end, muted, floor


class _Link:
    """One stream to Soniox."""

    def __init__(self, conn, sock, hears):
        self.conn, self.sock, self.hears = conn, sock, hears
        self.base = 0.0                          # the place of its first frame
        self.pos, self.at = 0.0, None            # ms it has been sent; when the last came (monotonic s)
        self.final_end = 0                       # where its newest final word ends, ms
        self.fin_pos = None                      # pos when it was asked to finalize
        self.live = False                        # what was kept has gone: audio goes straight to it
        self.closed = False                      # by us

    def went(self, frames):
        for _, ms, at, _ in frames:
            self.pos, self.at = self.pos + ms, at


class Source:
    """One page's audio. feed() is the page socket's thread's. open, shut, finalize, reopen, packet
    and end are the engine's, and never block it: the worker does what takes time."""

    def __init__(self, engine, connect, hears, rate, log=print, clock=time, lane=None):
        """connect() -> a socket to Soniox, told its config already: send(text or bytes),
        recv(timeout) -> text, close(). hears(conn) -> what else hears that stream: `tap` (its
        audio's id), feed(pcm), said(msg), packet(seq, text, prev, send(raw)), close().
        lane(lang) -> a source for that language's own stream, or None where there are none."""
        self._engine, self._connect, self._hears, self._rate = engine, connect, hears, rate
        self.key = None                              # what Soniox is told, to compare: whose `connect` and `hears` these are
        self._log, self._clock = log, clock
        self._jobs = queue.Queue()
        self.tape = Tape()
        self.since = None                            # the engine's: the place the next stream begins at
        self._next = 0.0                             # ...while it has not said
        self._link, self._want, self._ended, self.tries = None, False, False, 0
        self._again = None                           # the timer of the next try
        self.taken_by = None                         # another page's stream took this one's place
        self._make_lane, self.lanes = lane, {}       # lang -> its own stream's source; replaced whole, never changed
        self.lane = self.main = None                 # a language's own: its language, and the source it follows
        threading.Thread(target=self._work, daemon=True, name="soniox").start()

    # ---- the page's audio ------------------------------------------------------------
    def feed(self, pcm):
        if self._ended:
            return
        to = []
        with self.tape.lock:
            frame = self.tape.add(pcm, len(pcm) / 2 * 1000 / self._rate, self._clock.monotonic())
            for s in (self, *self.lanes.values()):
                link = s._link
                if link is not None and link.live:   # the others read it off the tape
                    link.went((frame,))
                    to.append(link)
        for link in to:
            self._send(link, pcm)

    @staticmethod
    def _send(link, pcm):
        try:
            link.sock.send(pcm)
        except Exception:                        # noqa: BLE001 -- its reader sees it gone
            pass
        link.hears.feed(pcm)

    # ---- the engine's ------------------------------------------------------------------
    def follow(self, old):
        """The page's next socket: its audio goes on from the last one's. Before anything is opened."""
        self.tape.follow(old.tape, old._rate == self._rate)

    def open(self):
        """Wanted open: now, and after any failure until shut."""
        self._want, self.tries = True, 0             # the last close was ours, not a fault
        self.tape.unmute()
        self._jobs.put(("open",))
        for f in self.lanes.values():
            f.open()

    def shut(self):
        """Held (or stopped): of what is said from now on only the last HELD_MS before the next open
        is heard. A stream still being opened is shut as soon as it is."""
        self._want = False
        self.tape.mute()
        self._jobs.put(("shut",))
        for f in self.lanes.values():
            f.shut()

    def set_lanes(self, langs):
        """The languages with a stream of their own (the engine's), each with the place its first
        begins at. One new is made, and opened if this one is wanted open; one no longer wanted ends."""
        if self._ended or self._make_lane is None:
            return
        have, keep = self.lanes, {}
        for lang in langs:
            f = have.get(lang)
            if f is None:
                f = self._make_lane(lang)
                f.lane, f.main, f.tape, f.since = lang, self, self.tape, langs[lang]
                if self._want:
                    f.open()
            keep[lang] = f
        self.lanes = keep                            # whole: the page socket's thread reads it as it is
        for lang, f in have.items():
            if lang not in keep:
                f.end()

    def tune(self, key, connect, hears, lane=None):
        """Other settings for Soniox, the same audio. Every stream opened from now on has them: this one's
        with reopen, or the next open; the languages' own end here, and set_lanes makes them anew."""
        with self.tape.lock:
            self.key, self._connect, self._hears, self._make_lane = key, connect, hears, lane
        lanes, self.lanes = self.lanes, {}
        for f in lanes.values():
            f.end()

    def finalize(self):
        self._jobs.put(("finalize",))

    def reopen(self):
        """A new stream in place of the one there is, from `since` as any other (from the finalize request,
        where the engine has not said): Soniox stopped punctuating, or is to be told something else."""
        self._jobs.put(("reopen", self._link))       # asked twice, it is done once

    def packet(self, seq, text, prev):
        """A row was sealed: the ears' readings of it are asked for."""
        self._jobs.put(("packet", seq, text, prev))

    def end(self):
        """The page's socket closed."""
        self._jobs.put(("end",))
        lanes, self.lanes = self.lanes, {}
        for f in lanes.values():
            f.end()

    # ---- the worker --------------------------------------------------------------------------
    def _work(self):
        while not self._ended:
            job = self._jobs.get()
            try:
                getattr(self, "_" + job[0])(*job[1:])
            except Exception as exc:                 # noqa: BLE001 -- one job's; the stream goes on
                self._log(f"[soniox] ERROR: {type(exc).__name__}: {str(exc)[:160]}", flush=True)

    def _open(self):
        if self._again is not None:                  # one try at a time, whoever asked for it
            self._again.cancel()
            self._again = None
        if self._link is not None or not self._want or self._ended:
            return
        conn, connect = next(_CONN), self._connect
        hears = self._hears(conn)
        try:
            sock = connect()
        except Exception as exc:                     # noqa: BLE001 -- what Soniox or the network said
            hears.close()
            return self._failed(conn, f"connect failed: {str(exc)[:120]}")
        link, tape = _Link(conn, sock, hears), self.tape
        with tape.lock:
            good = self._want and not self._ended and connect is self._connect
            if good:
                todo = tape.after(max(self._next if self.since is None else self.since, tape.floor))
                link.base = todo[0][3] if todo else tape.end
                self._link = link
                self._catch_up(link, todo)
        if not good:                                 # shut while it was being opened, or other settings came: reopen follows
            hears.close()
            return _close(sock)
        while todo:                                  # back to back; what comes meanwhile is on the tape
            for frame in todo:
                self._send(link, frame[0])
            with tape.lock:
                todo = tape.after(link.base + link.pos)
                if todo and todo[0][3] > link.base + link.pos + 1:
                    link.base = todo[0][3] - link.pos    # the network was slower than the room: some has run off the tape
                self._catch_up(link, todo)
        self._engine.post("heard", src=self, conn=conn, ev="open", tap=link.hears.tap, base=link.base)
        threading.Thread(target=self._read, args=(link,), daemon=True, name="soniox-read").start()

    @staticmethod
    def _catch_up(link, todo):
        """These go to it next; with none left it is live."""
        link.went(todo)
        link.live = not todo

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
                with self.tape.lock:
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
        self._link = None
        link.closed = True
        _close(link.sock)
        link.hears.close()
        self._next = link.base + link.final_end
        self._failed(link.conn, why)

    def _failed(self, conn, why):
        """It failed, or never opened: another, in a while."""
        if not self._want or self._ended:
            return
        self.tries += 1
        wait = RETRY_MS[min(self.tries, len(RETRY_MS)) - 1]
        self._engine.post("heard", src=self, conn=conn, ev="lost", why=why, tries=self.tries, wait_ms=wait)
        if self._again is not None:
            self._again.cancel()
        t = self._again = threading.Timer(wait / 1000, lambda: self._jobs.put(("open",)))
        t.daemon = True
        t.start()

    def _shut(self):
        link, self._link = self._link, None
        if link is not None:
            _end(link)

    def _finalize(self):
        link = self._link
        if link is not None and link.live:
            with self.tape.lock:
                link.fin_pos = link.pos
            try:
                link.sock.send(json.dumps({"type": "finalize"}))
            except Exception:                        # noqa: BLE001 -- its reader sees it gone
                pass

    def _reopen(self, link):
        if link is not None and link is self._link:
            self._link = None
            self._next = link.base + (link.fin_pos or 0)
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
        link, self._link = self._link, None
        if link is not None:
            _end(link)


def _end(link):
    """Closed by us, and nothing more of it is read. Soniox is not told that the audio has ended: it
    would work through all it was sent first."""
    link.closed = True
    _close(link.sock)
    link.hears.close()


def _close(sock):
    """The next stream does not wait for this. Soniox ends the session at once, and the connection a
    second later; told that the audio had ended, as late as 10 s after, and a stream opened anew
    because it was behind was further behind for it (2026-12-15)."""
    def close():
        try:
            sock.close()
        except Exception:                            # noqa: BLE001 -- gone already
            pass
    threading.Thread(target=close, daemon=True, name="soniox-close").start()
