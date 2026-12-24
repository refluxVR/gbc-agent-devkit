"""Streaming paired replay. Keep bounded evidence regardless of route length."""

from PIL import ImageChops


class FrameDiff:
    def __init__(self, folder, index):
        self.folder = folder
        self.prefix = f"route-{index:03}"
        self.previous = None
        self.after = False
        self.frames = 0
        self.changes = {
            key: {"count": 0, "first": None, "examples": []}
            for key in ("rgb", "oam", "memory")
        }
        self.shots = {}

    def _record(self, key, detail):
        row = self.changes[key]
        row["count"] += 1
        if len(row["examples"]) < 8:
            row["examples"].append(self.frames)
        if row["first"] is None:
            row["first"] = {"frame": self.frames, **detail}
            return True
        return False

    def _save(self, images, frame):
        if frame in self.shots:
            return
        files = {}
        for role, image in zip(("baseline", "candidate"), images, strict=True):
            name = f"{self.prefix}-{frame:06}-{role}.png"
            image.save(self.folder / name)
            files[role] = name
        self.shots[frame] = files

    def sample(self, baseline, candidate, left, right):
        if left[0] != right[0] or left[0] != self.frames + 1:
            raise RuntimeError("Replay frame mismatch")
        self.frames += 1
        images = (
            baseline.screen.image.convert("RGB"),
            candidate.screen.image.convert("RGB"),
        )
        new = False
        if self.after:
            self._save(images, self.frames)
        delta = ImageChops.difference(*images)
        rect = delta.getbbox()
        if rect:
            x, y, x2, y2 = rect
            new = self._record("rgb", {"region": [x, y, x2 - x, y2 - y]})
            if new:
                name = f"{self.prefix}-rgb-diff.png"
                delta.save(self.folder / name)
                self.changes["rgb"]["first"]["image"] = name
        a, b = left[1], right[1]
        if a != b:
            pos = next(i for i, (u, v) in enumerate(zip(a, b, strict=True)) if u != v)
            new |= self._record(
                "oam",
                {
                    "offset": pos,
                    "sprite": pos // 4,
                    "field": ("y", "x", "tile", "flags")[pos % 4],
                    "expected": a[pos],
                    "actual": b[pos],
                },
            )
        if left[2] != right[2]:
            key = next(k for k in left[2] if left[2][k] != right[2][k])
            new |= self._record(
                "memory",
                {"key": key, "expected": left[2][key], "actual": right[2][key]},
            )
        if new:
            if self.previous:
                self._save(self.previous, self.frames - 1)
            self._save(images, self.frames)
        self.after = new
        self.previous = images

    def result(self):
        first = [v["first"]["frame"] for v in self.changes.values() if v["first"]]
        return {
            "frames": self.frames,
            "first_frame": min(first, default=None),
            **self.changes,
            "evidence": self.shots,
        }
