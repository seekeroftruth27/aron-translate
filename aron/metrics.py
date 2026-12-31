"""Latency on the engine clock, with actual operator and projector receipts."""
from bisect import bisect_left, insort
from collections import Counter, defaultdict, deque
from math import isfinite

WINDOW, WORDS, RECENT_MS, EXPIRE_MS = 30, 50000, 120000, 90000


def valid(v):
    return type(v) in (float, int) and 0 <= v < 10**15 and isfinite(v)


def summary(ordered, total):
    n = len(ordered)
    if n:
        return dict(n=n, avg=total / n, p50=ordered[n // 2], p90=ordered[n * 9 // 10])


class Words:
    def __init__(self):
        self.recent, self.values, self.sorted, self.total = deque(maxlen=WORDS), deque(), [], 0

    def add(self, now, delay):
        if not valid(delay):
            return
        self.recent.append((now, delay))
        if len(self.values) >= WORDS:
            v = self.values.popleft()
            self.total -= v
            self.sorted.pop(bisect_left(self.sorted, v))
        self.values.append(delay)
        self.total += delay
        insort(self.sorted, delay)

    def read(self, now):
        while self.recent and self.recent[0][0] < now - RECENT_MS:
            self.recent.popleft()
        recent = sorted(v for _, v in self.recent)
        return dict(recent=summary(recent, sum(recent)), all=summary(self.sorted, self.total))


class PromptCache:
    """One observation per translation, shared by all views and the session record."""

    def __init__(self):
        self.window = deque(maxlen=WINDOW)
        self.n, self.model, self.last, self.misses = 0, None, None, 0

    def observe(self, cache, model):
        state = cache.get("state") if cache else None
        # Two are normal as a service begins: its first line, and the first with the mark before it, whose prompt is another.
        self.misses = (self.misses if self.model == model else 0) + 1 if state == "off" else 0
        repeated = self.misses > 2
        self.model, self.last = model, cache
        self.window.append(state)
        self.n += 1
        if state == "off" and (repeated or model.startswith("claude-")):
            why = "uncached" if model.startswith("claude-") else "consecutive misses"
            return f"Prompt cache miss for {model} ({cache['prompt']} prompt tokens at full price, {why})"

    def read(self):
        reported = sum(bool(state) for state in self.window)
        sample = dict(n=self.n, model=self.model, last=self.last, hits=self.window.count("hit"), reported=reported)
        if self.last and self.last.get("state") == "off":
            if self.model.startswith("claude-"):
                sample["hint"] = "Check the model’s minimum cacheable length against the prompt and glossary."
            elif self.model.startswith("gemini-"):
                sample["hint"] = "Check CT_GEMINI_CACHE and the cache creation messages in the console."
            else:
                sample["hint"] = "A first miss is normal. For repeated misses, check whether the prompt prefix changes."
        return sample


class Metrics:
    def __init__(self, clock):
        self.clock = clock
        self.clear()

    def clear(self):
        self.stages, self.count, self.reasons = defaultdict(lambda: deque(maxlen=WINDOW)), Counter(), Counter()
        self.words, self.pending = defaultdict(Words), {}
        self.receipt, self.missing = 0, 0
        self.cache = PromptCache()

    def stage(self, name, delay):
        if valid(delay):
            self.count[name] += 1
            self.stages[name].append(delay)

    def caption(self, c):
        """A caption of the first language; early: its beginning (aron/pipeline/early.py), whose words are ready from then on."""
        if c.get("band") or c["kind"] not in ("early", "final"):
            return
        m, now = len(c["text"].split()), self.clock.wall_ms()
        if c["kind"] == "early":
            self._entry(c["cap"], now)["early"].append((now, m))
            return
        times = [x for x in c.get("said") or () if valid(x)]
        if not m or not times:
            return
        ink = self._entry(c["cap"], now)
        ink.update(times=times, m=m, ready=now)
        for j, t in enumerate(times):
            self.words["w_ready"].add(now, self._ready(ink, j, now)-t)
        self._score(ink, now)

    @staticmethod
    def _ready(ink, j, at):
        """When the j-th word said was ready: with the beginning it was in, or with the caption."""
        return next((t for t, n in ink["early"] if (j+.5) * ink["m"] / len(ink["times"]) < n), at)

    def _entry(self, cap, now):
        if len(self.pending) >= 500 and cap not in self.pending:
            self.pending.pop(next(iter(self.pending)))
        return self.pending.setdefault(cap, dict(born=now, drawn={}, scored=set(), early=[]))

    def arrived(self, data):
        ink = self.pending.get(data.get("cap")) if isinstance(data.get("cap"), str) else None
        at, now = data.get("at"), self.clock.wall_ms()
        if not ink or "times" not in ink or "landed" in ink or not valid(at) or abs(now-at) > EXPIRE_MS:
            return
        ink["landed"] = at
        for j, t in enumerate(ink["times"]):
            self.words["w_cap"].add(now, self._ready(ink, j, at)-t)
        self._score(ink, now)

    def reveal(self, at, segs):
        now = self.clock.wall_ms()
        if not valid(at) or abs(now-at) > EXPIRE_MS:
            return
        self.receipt = at
        touched = set()
        for cap, i in segs:
            if 0 <= i < 2000:
                self._entry(cap, now)["drawn"].setdefault(i, at)
                touched.add(cap)
        for cap in touched:
            if cap in self.pending:
                self._score(self.pending[cap], now)

    def _score(self, ink, now):
        # A projector may draw a partial before the final text or the operator's receipt.
        times = ink.get("times", ())
        for j, t in enumerate(times):
            i = int((j+.5) * ink["m"] / len(times))
            at = ink["drawn"].get(i)
            if at is None:
                continue
            if j not in ink["scored"]:
                self.words["w_wall"].add(now, at-t)
                ink["scored"].add(j)
            if "landed" in ink and j not in ink.setdefault("delay", set()):
                self.words["w_reveal"].add(now, at-ink["landed"])
                ink["delay"].add(j)

    def read(self):
        now = self.clock.wall_ms()
        for cap, ink in list(self.pending.items()):
            if ink["born"] < now - EXPIRE_MS:
                # Another language's caption is drawn and has no times here. A projector's clock may be ahead of ours.
                if "times" in ink and self.receipt > ink["ready"]:
                    self.missing += len(ink["times"]) - len(ink["scored"])
                del self.pending[cap]
        return dict(window=WINDOW, cache=self.cache.read(), reasons=dict(self.reasons), receipt=self.receipt, missing=self.missing,
                    stages={k: dict(n=self.count[k], last=d[-1], avg=sum(d)/len(d),
                                    median_ms=round(sorted(d)[len(d)//2])) for k, d in self.stages.items()},
                    words={k: w.read(now) for k, w in self.words.items()})
