"""Observe explicit game counters at emulator frame boundaries."""

from . import memory as mem


def validate(spec, frames):
    refs = {"symbol", "vblank", "pause", "ly"}
    if (
        not isinstance(spec, dict)
        or "symbol" not in spec
        or spec.keys() - refs - {"type", "expected_interval", "max_missed_updates"}
    ):
        raise ValueError("Expected a cadence symbol and supported counter options")
    for field in refs & spec.keys():
        key = spec[field]
        if not isinstance(key, str) or not (
            mem.LABEL.fullmatch(key) or mem.ADDRESS.fullmatch(key)
        ):
            raise ValueError("Invalid cadence address or symbol")
    if spec.get("type", "u8") not in ("u8", "u16_le"):
        raise ValueError("Invalid cadence counter type")
    for key, low in (("expected_interval", 1), ("max_missed_updates", 0)):
        if key in spec and (
            type(spec[key]) is not int or not low <= spec[key] <= frames
        ):
            raise ValueError("Invalid cadence threshold")


class Cadence:
    def __init__(self, spec, memory, symbols):
        self.spec = spec
        self.memory = memory
        self.symbols = symbols
        self.dtype = spec.get("type", "u8")
        self.mask = mem.MAXIMUM[self.dtype]
        self.interval = spec.get("expected_interval", 1)
        self.previous = self.counters()
        self.gap = self.missed = self.updates = self.active = self.paused = 0
        self.longest = self.streak = self.observed = 0
        self.first = self.invalid = self.peak = None
        self.vblanks = 0

    def read(self, field, byte=False):
        return mem.read(
            self.memory,
            self.spec[field],
            {"type": "u8" if byte else self.dtype, "gte": 0},
            self.symbols,
        )[0]

    def counters(self):
        return {key: self.read(key) for key in ("symbol", "vblank") if key in self.spec}

    def sample(self, frame):
        current = self.counters()
        steps = {
            key: (v - self.previous[key]) & self.mask for key, v in current.items()
        }
        self.previous = current
        if "pause" in self.spec and self.read("pause", True):
            self.paused += 1
            self.streak = self.gap = 0
            return
        self.active += 1
        self.streak += 1
        self.observed = max(self.observed, self.streak)
        if "ly" in self.spec:
            ly = self.read("ly", True)
            if ly > 153:
                raise ValueError("Expected an instrumented LY sample from 0 to 153")
            self.peak = max(ly, self.peak or 0)
        if "vblank" in steps:
            self.vblanks += steps["vblank"]
            if steps["vblank"] != 1 and self.invalid is None:
                self.invalid = (frame, "expected one VBlank tick")
        if steps["symbol"] > 1 and self.invalid is None:
            self.invalid = (frame, "counter jumped or reset")
        self.updates += steps["symbol"]
        if steps["symbol"]:
            self.gap = 0
        else:
            self.gap += 1
            self.longest = max(self.longest, self.gap)
            if self.gap % self.interval == 0:
                self.missed += 1
                if self.first is None:
                    self.first = frame

    def result(self):
        r = dict(
            active_frames=self.active,
            paused_frames=self.paused,
            updates=self.updates,
            longest_unchanged=self.longest,
            missed_updates=self.missed,
            first_missed_frame=self.first,
            expected_interval=self.interval,
            scope="Emulator frame samples of game counters",
        )
        if "ly" in self.spec:
            r["max_sampled_ly"] = self.peak
        if "vblank" in self.spec:
            r["vblank_ticks"] = self.vblanks
        errors = []
        if self.invalid:
            errors.append("Frame %d: %s" % self.invalid)
        if self.observed < self.interval:
            errors.append("Insufficient unpaused cadence samples")
        if self.missed > self.spec.get("max_missed_updates", 0):
            errors.append(
                f"Frame {self.first}: missed update budget exceeded ({self.missed})"
            )
        return r, errors


def summary(results):
    rows = [w["cadence"] for r in results for w in r["watches"] if "cadence" in w]
    return {
        k: sum(row[k] for row in rows)
        for k in ("updates", "missed_updates", "active_frames", "paused_frames")
    }
