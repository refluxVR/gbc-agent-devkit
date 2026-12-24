"""Optional independent SameBoy bus probe and cross-emulator checkpoints."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .build import digest
from .devkit import inspect_bytes
from .qa import _unique_fields, validate
from .reporting import private_folder
from .watch import box

KEYS = ("right", "left", "up", "down", "a", "b", "select", "start")


def _required(key):
    value = os.getenv(key)
    if not value or not Path(value).is_absolute() or not Path(value).is_file():
        raise NotImplementedError(
            f"Set {key} to an absolute path for the optional SameBoy probe"
        )
    return Path(value)


def _layout(image):
    # Compare pixel groups independently of a one-to-one palette substitution.
    table = {}
    return [table.setdefault(rgb, len(table)) for rgb in image.getdata()]


def _probe(helper, boot, cart, route, tmp):
    commands = []
    total = 0
    for step in route["steps"]:
        mask = sum(1 << KEYS.index(k) for k in step.get("keys", []))
        commands.append(f"{step['frames']} {mask} {int('check' in step)}\n")
        total += step["frames"]
    p = subprocess.run(
        [helper, cart, boot],
        input="".join(commands).encode(),
        cwd=tmp,
        capture_output=True,
        timeout=180,
    )
    if p.returncode:
        raise RuntimeError("SameBoy probe failed")
    stats = json.loads(p.stdout)
    if not isinstance(stats, dict) or any(
        type(stats.get(k)) is not int
        for k in ("frames", "boot_end", "vram", "oam", "first", "address", "ly", "mode")
    ):
        raise ValueError("Unexpected SameBoy response")
    if stats["frames"] != total or not 0 < stats["boot_end"] < total:
        raise ValueError("SameBoy did not finish booting within the route")
    return stats


def _checkpoints(cart, route, tmp, folder, index, boot_end):
    from PIL import Image, ImageChops
    from pyboy import PyBoy

    player = PyBoy(str(cart), window="null", sound_emulated=False)
    results = []
    try:
        player.set_emulation_speed(0)
        frame = 0
        held = set()
        for step in route["steps"]:
            keys = set(step.get("keys", []))
            for key in sorted(held - keys):
                player.button_release(key)
            for key in sorted(keys - held):
                player.button_press(key)
            held = keys
            if not player.tick(step["frames"], render=True):
                raise RuntimeError("PyBoy stopped early")
            frame += step["frames"]
            if "check" not in step:
                continue
            if frame <= boot_end:
                raise ValueError("Move checkpoints past SameBoy boot")
            rect = box(step["check"].get("region", [0, 0, 160, 144]))
            a = player.screen.image.convert("RGB").crop(rect)
            b = Image.frombytes(
                "RGB", (160, 144), (tmp / f"{len(results) + 1}.rgb").read_bytes()
            ).crop(rect)
            delta = ImageChops.difference(a, b)
            bounds = delta.getbbox()
            row = dict(
                frame=frame,
                crop_xyxy=rect,
                difference_xyxy=bounds,
                same_layout=not bounds or _layout(a) == _layout(b),
                pyboy_sha256=digest(a.tobytes()),
                sameboy_sha256=digest(b.tobytes()),
            )
            if bounds and not any("images" in r for r in results):
                row["images"] = {}
                for key, im in (("pyboy", a), ("sameboy", b), ("difference", delta)):
                    filename = f"route-{index}-{frame}-{key}.png"
                    im.save(folder / filename)
                    row["images"][key] = filename
            results.append(row)
    finally:
        player.stop(save=False)
    return results


def verify_timing(rom, plan, strict_rgb=False):
    helper = _required("GBC_SAMEBOY")
    boot = _required("GBC_CGB_BOOT")
    if boot.stat().st_size != 2304:
        raise ValueError("Expected a 2304-byte CGB boot image")
    raw = Path(plan).read_bytes()
    routes = json.loads(raw, object_pairs_hook=_unique_fields)
    validate(routes)
    data = Path(rom).read_bytes()
    meta = inspect_bytes(data)
    if meta["errors"]:
        raise ValueError(", ".join(meta["errors"]))
    checks = sum("check" in s for r in routes for s in r["steps"])
    if not 1 <= checks <= 512 or any(
        not any("check" in s for s in r["steps"]) for r in routes
    ):
        raise ValueError("Require a checkpoint per route and at most 512 in total")
    folder = private_folder(".", "timing")
    rows = []
    for i, r in enumerate(routes, 1):
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            cart = tmp / "game.gbc"
            cart.write_bytes(data)
            stats = _probe(helper, boot, cart, r, tmp)
            shots = _checkpoints(cart, r, tmp, folder, i, stats["boot_end"])
            rows.append(dict(name=r["name"], bus=stats, checkpoints=shots))
    mismatch = sum(
        bool(c["difference_xyxy"]) for row in rows for c in row["checkpoints"]
    )
    risks = sum(row["bus"]["vram"] + row["bus"]["oam"] for row in rows)
    errors = []
    if risks:
        errors.append("Writes attempted in restricted LCD modes")
    if strict_rgb and mismatch:
        errors.append("Strict cross-emulator RGB mismatch")
    first = next(
        (
            dict(
                route_index=i,
                frame=b["first"],
                address=hex(b["address"]),
                mode=b["mode"],
                ly=b["ly"],
            )
            for i, row in enumerate(rows, 1)
            if (b := row["bus"])["first"]
        ),
        None,
    )
    path = folder / "report.json"
    result = dict(
        status="FAIL" if errors else "CAPTURED" if mismatch else "PASS",
        scope="SameBoy LCD write probe and RGB checkpoints only. Run qa separately.",
        restricted_writes=risks,
        first_write=first,
        checkpoints=checks,
        rgb_differences=mismatch,
        layout_differences=sum(
            not c["same_layout"] for r in rows for c in r["checkpoints"]
        ),
        errors=errors,
        report=str(path),
    )
    if mismatch:
        result["warnings"] = [
            "Check palette and boot alignment before attributing differences to timing."
        ]
    path.write_text(
        json.dumps(
            dict(
                **result,
                devkit=__version__,
                schema_version=1,
                rom_sha256=meta["sha256"],
                boot_sha256=digest(boot.read_bytes()),
                probe_sha256=digest(helper.read_bytes()),
                plan_sha256=digest(raw),
                strict_rgb=strict_rgb,
                routes=rows,
            ),
            indent=2,
        )
    )
    return result
