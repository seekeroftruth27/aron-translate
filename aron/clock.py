"""Time, as an input (V3-DESIGN.md §5)."""
import time


class Clock:
    def mono(self):
        """Seconds, for durations."""
        return time.monotonic()

    def wall_ms(self):
        """Epoch milliseconds, for stamps."""
        return int(time.time() * 1000)


class FakeClock(Clock):
    def __init__(self, wall_ms=1_700_000_000_000):
        self.t, self.w0 = 0.0, wall_ms

    def mono(self):
        return self.t

    def wall_ms(self):
        return self.w0 + int(self.t * 1000)

    def advance(self, s):
        self.t += s
