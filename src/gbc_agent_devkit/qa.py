"""Reproducible, isolated PyBoy routes with explicit checkpoint evidence."""

import hashlib
import json
import re
import tempfile
from contextlib import nullcontext
from importlib.metadata import version
from pathlib import Path

from .devkit import inspect_bytes
from .watch import Watch, box, validate_watch

BUTTONS = {"up", "down", "left", "right", "a", "b", "start", "select"}


def _fields(obj, keys):
    if not isinstance(obj, dict) or obj.keys() - keys:
        raise ValueError(f"Expected object with fields from {sorted(keys)}")


def _number(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected integer in {low}..{high}")
    return value


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate field: {key}")
        result[key] = value
    return result


def validate(routes):
    if not isinstance(routes, list) or not 1 <= len(routes) <= 512:
        raise ValueError("Expected 1..512 routes")
    names = set()
    total = 0
    for route in routes:
        _fields(route, {"name", "steps", "max_line"})
        name = route.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Each route needs a unique name")
        names.add(name)
        if "max_line" in route:
            _number(route["max_line"], 0, 10)
        steps = route.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ValueError("Expected nonempty steps")
        for step in steps:
            _fields(step, {"keys", "frames", "check", "watch"})
            total += _number(step.get("frames"), 1, 36000)
            if total > 1000000:
                raise ValueError("Suite exceeds one million frames")
            keys = step.get("keys", [])
            if (
                not isinstance(keys, list)
                or any(not isinstance(k, str) or k not in BUTTONS for k in keys)
                or len(keys) != len(set(keys))
            ):
                raise ValueError("Expected a list of distinct buttons")
            if "watch" in step:
                validate_watch(step["watch"], step["frames"])
            if "check" not in step:
                continue
            check = step["check"]
            _fields(check, {"region", "rgb_sha256", "memory"})
            box(check.get("region", [0, 0, 160, 144]))
            if "rgb_sha256" in check and (
                not isinstance(check["rgb_sha256"], str)
                or not re.fullmatch("[0-9a-f]{64}", check["rgb_sha256"])
            ):
                raise ValueError("Invalid lowercase RGB SHA-256")
            memory = check.get("memory", {})
            if not isinstance(memory, dict):
                raise ValueError("Expected memory object")  # noqa: TRY004 - invalid JSON field
            for address, expected in memory.items():
                if not re.fullmatch("0x[0-9a-fA-F]{4}", address):
                    raise ValueError("Expected address like 0xc012")
                _number(expected, 0, 255)
        if "max_line" not in route and not any(
            "check" in s or "watch" in s for s in steps
        ):
            raise ValueError(f"{name} needs check, watch or max_line")


def line_peak(oam, lcdc):
    """Count Y matches, including offscreen X. Return peak and first line."""
    if lcdc & 0x82 != 0x82:
        return 0, None
    height = 16 if lcdc & 4 else 8
    events = {}
    for raw in oam[::4]:
        start = max(0, raw - 16)
        end = min(144, raw - 16 + height)
        if start < end:
            events[start] = events.get(start, 0) + 1
            events[end] = events.get(end, 0) - 1
    peak = active = 0
    line = None
    for y in sorted(events):
        active += events[y]
        if active > peak:
            peak, line = active, y
    return peak, line


def _checkpoint(p, check, frame, path):
    image = p.screen.image.convert("RGB")
    image.save(path)
    x, y, w, h = check.get("region", [0, 0, 160, 144])
    pixels = image.crop((x, y, x + w, y + h)).tobytes()
    digest = hashlib.sha256(pixels).hexdigest()
    errors = []
    if "rgb_sha256" in check and digest != check["rgb_sha256"]:
        errors.append(f"Frame {frame}: RGB mismatch, expected {check['rgb_sha256']}")
    values = {}
    for addr, expected in check.get("memory", {}).items():
        values[addr] = p.memory[int(addr, 16)]
        if values[addr] != expected:
            errors.append(
                f"Frame {frame}: {addr} expected {expected}, got {values[addr]}"
            )
    return {
        "frame": frame,
        "screenshot": path.name,
        "region": [x, y, w, h],
        "rgb_sha256": digest,
        "memory": values,
        "errors": errors,
    }


def _play(p, route, output, index):
    p.set_emulation_speed(0)
    held = set()
    frame = 0
    checks, errors, watches = [], [], []
    peak = {"count": 0, "frame": None, "line": None}
    over_limit_frames = 0
    asserted = "max_line" in route
    for step in route["steps"]:
        keys = set(step.get("keys", []))
        for key in sorted(held - keys):
            p.button_release(key)
        for key in sorted(keys - held):
            p.button_press(key)
        held = keys
        context = nullcontext()
        if "watch" in step:
            spec = step["watch"]
            asserted |= bool(spec.keys() - {"region", "audio"}) or spec.get(
                "audio"
            ) in ("quiet", "active")
            context = Watch(
                spec, p, frame, output / f"route-{index:03}-from-{frame + 1:06}.wav"
            )
        with context as watcher:
            for _ in range(step["frames"]):
                if not p.tick(1, render=True):
                    raise RuntimeError("Emulator stopped early")
                frame += 1
                count, line = line_peak(p.memory[0xFE00:0xFEA0], p.memory[0xFF40])
                if count > route.get("max_line", 10):
                    over_limit_frames += 1
                if count > peak["count"]:
                    peak = {"count": count, "frame": frame, "line": line}
                if watcher:
                    watcher.sample(p, frame)
        if watcher:
            window = watcher.result(frame)
            watches.append(window)
            errors.extend(window["errors"])
        if "check" in step:
            spec = step["check"]
            asserted |= "rgb_sha256" in spec or bool(spec.get("memory"))
            shot = output / f"route-{index:03}-frame-{frame:06}.png"
            result = _checkpoint(p, spec, frame, shot)
            checks.append(result)
            errors.extend(result["errors"])
    if "max_line" in route and peak["count"] > route["max_line"]:
        errors.append(f"OAM line peak {peak['count']} exceeds {route['max_line']}")
    status = "failed" if errors else ("passed" if asserted else "captured")
    return {
        "name": route["name"],
        "status": status,
        "frames": frame,
        "oam_peak": peak,
        "over_limit_frames": over_limit_frames,
        "checkpoints": checks,
        "watches": watches,
        "errors": errors,
    }


def run_suite(rom, plan, output="artifacts", save=None):
    from pyboy import PyBoy

    raw = Path(plan).read_bytes()
    routes = json.loads(raw, object_pairs_hook=_unique_fields)
    validate(routes)
    audio = any(
        "audio" in step.get("watch", {}) for route in routes for step in route["steps"]
    )
    if audio and tuple(int(n) for n in version("pyboy").split(".")[:2]) < (2, 9):
        raise ValueError("Audio windows require PyBoy >= 2.9")
    data = Path(rom).read_bytes()
    meta = inspect_bytes(data)
    if meta["errors"]:
        raise ValueError(", ".join(meta["errors"]))
    ram = None
    if save is not None:
        ram = Path(save).read_bytes()
        kib = {2: 8, 3: 32, 4: 128, 5: 64}.get(data[0x149])
        if data[0x147] not in (0x03, 0x13, 0x1B) or not kib or len(ram) != kib * 1024:
            raise ValueError(
                "Expected matching raw SRAM for MBC1/3/5 + RAM + battery (no RTC)"
            )
    root = Path(output)
    root.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="qa-", dir=root))
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        cart = Path(tmp) / "game.gbc"
        cart.write_bytes(data)
        for index, route in enumerate(routes, 1):
            if ram is not None:
                cart.with_suffix(".gbc.ram").write_bytes(ram)
            p = PyBoy(str(cart), window="null", sound_emulated=audio)
            try:
                results.append(_play(p, route, folder, index))
            finally:
                p.stop(save=False)
    report = {
        "rom_sha256": meta["sha256"],
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "save_sha256": hashlib.sha256(ram).hexdigest() if ram else None,
        "pyboy": version("pyboy"),
        "sound_emulated": audio,
        "routes": results,
        "errors": [r["name"] for r in results if r["errors"]],
    }
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    (folder / "plan.json").write_bytes(raw)
    return dict(
        report=str(folder / "report.json"),
        errors=report["errors"],
        **{
            state: sum(r["status"] == state for r in results)
            for state in ("passed", "failed", "captured")
        },
    )
