"""Per-step visual timing and stereo evidence from emulated frames."""

import hashlib
import re
import wave

from . import cadence


def box(rect):
    if (
        not isinstance(rect, list)
        or len(rect) != 4
        or any(type(n) is not int for n in rect)
    ):
        raise ValueError("Expected integer [x,y,width,height]")
    x, y, w, h = rect
    if not (0 <= x < x + w <= 160 and 0 <= y < y + h <= 144):
        raise ValueError("Region outside 160x144")
    return x, y, x + w, y + h


def validate_watch(spec, frames):
    allowed = {
        "region",
        "first_change_by",
        "max_unchanged",
        "stable",
        "audio",
        "sequence_sha256",
        "scroll_x",
        "cadence",
    }
    if not isinstance(spec, dict) or not spec or spec.keys() - allowed:
        raise ValueError(f"Expected watch fields from {sorted(allowed)}")
    if "sequence_sha256" in spec and (
        not isinstance(spec["sequence_sha256"], str)
        or not re.fullmatch("[0-9a-f]{64}", spec["sequence_sha256"])
    ):
        raise ValueError("Invalid lowercase sequence SHA-256")
    if "cadence" in spec:
        cadence.validate(spec["cadence"], frames)
    if "scroll_x" in spec:
        scroll = spec["scroll_x"]
        if (
            not isinstance(scroll, dict)
            or set(scroll) != {"line", "delta"}
            or type(scroll["line"]) is not int
            or not 0 <= scroll["line"] < 144
            or type(scroll["delta"]) is not int
            or not -128 <= scroll["delta"] <= 127
        ):
            raise ValueError("Expected scroll_x line 0..143 and signed byte delta")
    if "region" in spec:
        box(spec["region"])
    for key, low in (("first_change_by", 1), ("max_unchanged", 0)):
        if key in spec and (
            type(spec[key]) is not int or not low <= spec[key] <= frames
        ):
            raise ValueError(f"Invalid watch.{key} for this step")
    if "stable" in spec and (
        spec["stable"] is not True
        or "first_change_by" in spec
        or "max_unchanged" in spec
    ):
        raise ValueError("Use stable:true without motion checks")
    if "audio" in spec and spec["audio"] not in ("active", "quiet", "record"):
        raise ValueError("Expected audio active, quiet or record")


class Watch:
    def __init__(self, spec, p, start, path, symbols=None):
        self.cadence = (
            cadence.Cadence(spec["cadence"], p.memory, symbols or {})
            if "cadence" in spec
            else None
        )
        self.spec = spec
        self.start = start
        self.rect = box(spec.get("region", [0, 0, 160, 144]))
        self.digest = hashlib.sha256()
        self.previous = self._pixels(p)
        self.unchanged = self.longest = self.changes = 0
        self.first = None
        self.path = path
        self.rate = p.sound.sample_rate if "audio" in spec else None
        self.active = self.samples = 0
        self.onset = None
        self.wav = None
        self.scroll = spec.get("scroll_x")
        self.mismatch = None
        if self.scroll:
            self.x = p.screen.tilemap_position_list[self.scroll["line"]][0]

    def _pixels(self, p):
        return p.screen.image.crop(self.rect).convert("RGB").tobytes()

    def __enter__(self):
        if "audio" in self.spec:
            self.wav = wave.open(str(self.path), "wb")
            self.wav.setparams((2, 2, self.rate, 0, "NONE", "NONE"))
        return self

    def __exit__(self, *exc):
        if self.wav:
            self.wav.close()

    def sample(self, p, frame):
        if self.cadence:
            self.cadence.sample(frame)
        if self.scroll:
            x = p.screen.tilemap_position_list[self.scroll["line"]][0]
            delta = (x - self.x + 128) % 256 - 128
            if delta != self.scroll["delta"] and self.mismatch is None:
                self.mismatch = dict(frame=frame, actual=delta)
            self.x = x
        pixels = self._pixels(p)
        self.digest.update(pixels)
        if pixels == self.previous:
            self.unchanged += 1
            self.longest = max(self.longest, self.unchanged)
        else:
            self.changes += 1
            self.first = self.first or frame
            self.unchanged = 0
        self.previous = pixels
        if self.wav:
            pcm = p.sound.ndarray
            self.samples += len(pcm)
            if len(pcm) and (pcm != pcm[0]).any():
                self.active += 1
                self.onset = self.onset or frame
            self.wav.writeframesraw((pcm.astype("int16") * 256).astype("<i2").tobytes())

    def result(self, end):
        errors = []
        spec = self.spec
        digest = self.digest.hexdigest()
        if "sequence_sha256" in spec and digest != spec["sequence_sha256"]:
            errors.append("RGB sequence mismatch")
        if self.mismatch:
            errors.append(
                f"Frame {self.mismatch['frame']}: SCX delta expected "
                f"{self.scroll['delta']}, got {self.mismatch['actual']}"
            )
        offset = self.first - self.start if self.first else None
        if "first_change_by" in spec and (
            offset is None or offset > spec["first_change_by"]
        ):
            errors.append("Missed first change deadline")
        if "max_unchanged" in spec and self.longest > spec["max_unchanged"]:
            errors.append("Too many consecutive unchanged frames")
        if spec.get("stable") and self.changes:
            errors.append("Region changed")
        if self.wav:
            if not self.samples:
                errors.append("No audio samples")
            elif spec["audio"] == "active" and not self.active:
                errors.append("Expected audio activity")
            elif spec["audio"] == "quiet" and self.active:
                errors.append("Unexpected audio activity")
        result = {
            "sequence_sha256": digest,
            "start": self.start + 1,
            "end": end,
            "changed_frames": self.changes,
            "first_change_after": offset,
            "longest_unchanged": self.longest,
            "errors": [f"Frames {self.start + 1}-{end}: {e}" for e in errors],
        }
        if self.cadence:
            result["cadence"], issues = self.cadence.result()
            result["errors"].extend(issues)
        if self.scroll:
            result["scroll_x"] = dict(**self.scroll, first_mismatch=self.mismatch)
        if self.wav:
            result.update(
                wav=self.path.name,
                active_frames=self.active,
                first_active_frame=self.onset,
                stereo_samples=self.samples,
            )
        return result
