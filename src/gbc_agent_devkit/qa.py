"""Reproducible, isolated PyBoy routes with explicit checkpoint evidence."""

import hashlib
import json
import re
import tempfile
from contextlib import ExitStack, closing, nullcontext
from importlib.metadata import version
from pathlib import Path

from . import __version__
from . import memory as mem
from .build import companion, digest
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
                mem.condition(address, expected)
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


def _checkpoint(p, check, frame, path, symbols):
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
        value, low, high = mem.read(p.memory, addr, expected, symbols)
        values[addr] = value
        if not low <= value <= high:
            goal = str(low) if low == high else f"{low}..{high}"
            errors.append(f"Frame {frame}: {addr} expected {goal}, got {value}")
    return {
        "frame": frame,
        "screenshot": path.name,
        "region": [x, y, w, h],
        "rgb_sha256": digest,
        "memory": values,
        "errors": errors,
    }


def _play(p, route, output, index, symbols=None):
    results = []
    for _ in _replay(p, route, output, index, symbols, results):
        pass
    return results[0]


def _replay(p, route, output, index, symbols, results):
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
                spec,
                p,
                frame,
                output / f"route-{index:03}-from-{frame + 1:06}.wav",
                symbols,
            )
        with context as watcher:
            for n in range(step["frames"]):
                if not p.tick(1, render=True):
                    raise RuntimeError("Emulator stopped early")
                frame += 1
                oam = bytes(p.memory[0xFE00:0xFEA0])
                count, line = line_peak(oam, p.memory[0xFF40])
                if count > route.get("max_line", 10):
                    over_limit_frames += 1
                if count > peak["count"]:
                    peak = {"count": count, "frame": frame, "line": line}
                if watcher:
                    watcher.sample(p, frame)
                values = {}
                if n + 1 == step["frames"] and "check" in step:
                    spec = step["check"]
                    asserted |= "rgb_sha256" in spec or bool(spec.get("memory"))
                    shot = output / f"route-{index:03}-frame-{frame:06}.png"
                    result = _checkpoint(p, spec, frame, shot, symbols or {})
                    checks.append(result)
                    errors.extend(result["errors"])
                    values = result["memory"]
                yield frame, oam, values
        if watcher:
            window = watcher.result(frame)
            watches.append(window)
            errors.extend(window["errors"])
    if "max_line" in route and peak["count"] > route["max_line"]:
        errors.append(f"OAM line peak {peak['count']} exceeds {route['max_line']}")
    status = "FAIL" if errors else ("PASS" if asserted else "CAPTURED")
    results.append(
        {
            "name": route["name"],
            "status": status,
            "frames": frame,
            "oam_peak": peak,
            "over_limit_frames": over_limit_frames,
            "checkpoints": checks,
            "watches": watches,
            "errors": errors,
        }
    )


def _input(rom, routes, ram):
    data = Path(rom).read_bytes()
    meta = inspect_bytes(data)
    if meta["errors"]:
        raise ValueError(", ".join(meta["errors"]))
    need_symbols = any(
        not mem.ADDRESS.fullmatch(key) for key, _ in mem.references(routes)
    )
    sym = companion(rom, data, "sym") if need_symbols else None
    symbols = mem.resolve(routes, sym) if need_symbols else {}
    if ram is not None:
        kib = {2: 8, 3: 32, 4: 128, 5: 64}.get(data[0x149])
        if data[0x147] not in (0x03, 0x13, 0x1B) or not kib or len(ram) != kib * 1024:
            raise ValueError(
                "Expected matching raw SRAM for MBC1/3/5 + RAM + battery (no RTC)"
            )
    return (
        data,
        symbols,
        dict(rom_sha256=meta["sha256"], sym_sha256=digest(sym) if sym else None),
    )


def _machine(stack, cart, ram, audio):
    from pyboy import PyBoy

    if ram is not None:
        cart.with_suffix(".gbc.ram").write_bytes(ram)
    p = PyBoy(str(cart), window="null", sound_emulated=audio)
    stack.callback(p.stop, save=False)
    return p


def _paired(route, index, folder, machines, inputs):
    from .compare import FrameDiff

    diff = FrameDiff(folder, index)
    results = []
    with ExitStack() as stack:
        streams = [
            stack.enter_context(
                closing(_replay(machine, route, output, index, source[1], results))
            )
            for machine, output, source in zip(
                machines, (folder / "baseline", folder), inputs, strict=True
            )
        ]
        for left, right in zip(*streams, strict=True):
            diff.sample(*machines, left, right)
    baseline, candidate = results
    changes = diff.result()
    candidate["baseline"] = baseline
    candidate["comparison"] = changes
    if baseline["errors"]:
        candidate["errors"].append("Baseline assertion failed")
    if changes["first_frame"] is not None:
        candidate["errors"].append(f"ROM difference at frame {changes['first_frame']}")
    if candidate["errors"]:
        candidate["status"] = "FAIL"
    return candidate


def run_suite(
    rom,
    plan,
    output="artifacts",
    save=None,
    *,
    require_assertions=False,
    selected=(),
    baseline_save=None,
    required=(),
    compare=None,
):

    raw = Path(plan).read_bytes()
    routes = json.loads(raw, object_pairs_hook=_unique_fields)
    validate(routes)
    if selected:
        if set(selected) - {r["name"] for r in routes}:
            raise ValueError("Unknown --route")
        routes = [r for r in routes if r["name"] in selected]
    audio = any(
        "audio" in step.get("watch", {}) for route in routes for step in route["steps"]
    )
    if audio and tuple(int(n) for n in version("pyboy").split(".")[:2]) < (2, 9):
        raise ValueError("Audio windows require PyBoy >= 2.9")
    ram = Path(save).read_bytes() if save is not None else None
    if baseline_save is not None and (compare is None or save is None):
        raise ValueError("--baseline-save requires --compare and --save")
    seeds = [ram]
    inputs = [_input(rom, routes, ram)]
    if compare is not None:
        previous = (
            Path(baseline_save).read_bytes() if baseline_save is not None else ram
        )
        seeds.insert(0, previous)
        inputs.insert(0, _input(compare, routes, previous))
        if previous is not None:
            inputs[0][2]["save_sha256"] = digest(previous)
    root = Path(output)
    if root.is_symlink():
        raise ValueError("Refusing symlink evidence directory")
    root.mkdir(parents=True, exist_ok=True)
    folder = root / Path(tempfile.mkdtemp(prefix="qa-", dir=root)).name
    results = []
    if compare is not None:
        (folder / "baseline").mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        carts = []
        for i, source in enumerate(inputs):
            cart = Path(tmp) / f"rom{i}.gbc"
            cart.write_bytes(source[0])
            carts.append(cart)
        for index, route in enumerate(routes, 1):
            with ExitStack() as stack:
                machines = [
                    _machine(stack, cart, seed, audio)
                    for cart, seed in zip(carts, seeds, strict=True)
                ]
                if compare is None:
                    result = _play(machines[0], route, folder, index, inputs[0][1])
                else:
                    result = _paired(route, index, folder, machines, inputs)
                results.append(result)
    report = {
        "schema_version": 1,
        "devkit": __version__,
        "emulator": "pyboy",
        **inputs[-1][2],
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "save_sha256": hashlib.sha256(ram).hexdigest() if ram else None,
        "pyboy": version("pyboy"),
        "sound_emulated": audio,
        "routes": results,
        "errors": [r["name"] for r in results if r["errors"]],
    }
    summary = {}
    if any("cadence" in w for r in results for w in r["watches"]):
        from .cadence import summary as cadence_summary

        current = cadence_summary(results)
        stats = {"candidate": current}
        if compare is not None:
            base = cadence_summary([r["baseline"] for r in results])
            stats.update(
                baseline=base, delta={k: v - base[k] for k, v in current.items()}
            )
        report["cadence"] = summary["cadence"] = stats
    if baseline_save is not None:
        summary["separate_saves"] = report["separate_saves"] = True
    if selected:
        report["selected_routes"] = summary["selected_routes"] = [
            r["name"] for r in routes
        ]
    if compare is not None:
        summary["baseline"] = inputs[0][2]
        summary["comparison"] = [
            {
                "route": r["name"],
                "frames": r["frames"],
                "first_frame": r["comparison"]["first_frame"],
                **{k: r["comparison"][k] for k in ("rgb", "oam", "memory")},
            }
            for r in results
        ]
        report["baseline"] = inputs[0][2]
    by_name = {r["name"]: r for r in results}
    report["required_routes"] = {
        name: by_name[name]["status"] if name in by_name else "NOT_RUN"
        for name in required
    }
    report["require_assertions"] = require_assertions
    report["errors"].extend(
        name
        for name, status in report["required_routes"].items()
        if status == "NOT_RUN"
    )
    report["errors"].extend(
        r["name"]
        for r in results
        if r["status"] == "CAPTURED"
        and (require_assertions or r["name"] in report["required_routes"])
    )
    report["status"] = (
        "FAIL"
        if report["errors"]
        else "CAPTURED"
        if any(r["status"] == "CAPTURED" for r in results)
        else "PASS"
    )
    for i, r in enumerate(results, 1):
        for side, run in (("baseline", r.get("baseline", {})), ("candidate", r)):
            if run.get("errors"):
                summary["first_failure"] = {
                    "route_index": i,
                    "side": side,
                    "reason": run["errors"][0],
                }
                break
        if "first_failure" in summary:
            break
    if "first_failure" in summary:
        report["first_failure"] = summary["first_failure"]
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    (folder / "plan.json").write_bytes(raw)
    return dict(
        **summary,
        frames=sum(r["frames"] for r in results),
        status=report["status"],
        required_routes=report["required_routes"],
        report=str(folder / "report.json"),
        errors=report["errors"],
        **{
            key: sum(r["status"] == state for r in results)
            for key, state in (
                ("passed", "PASS"),
                ("failed", "FAIL"),
                ("captured", "CAPTURED"),
            )
        },
    )
