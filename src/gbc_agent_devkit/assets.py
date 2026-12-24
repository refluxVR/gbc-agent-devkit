"""Strict CGB tile exporter. Never silently discard an opaque color."""

import hashlib
import json
import re
import tempfile
from pathlib import Path

from . import __version__


def pack_palettes(sets, limit):
    palettes = []
    for colors in sorted(set(sets), key=lambda c: (-len(c), sorted(c))):
        choices = [
            (len(colors - p), i)
            for i, p in enumerate(palettes)
            if len(p | colors) <= limit
        ]
        if choices:
            palettes[min(choices)[1]] |= colors
        elif len(palettes) < 8:
            palettes.append(set(colors))
        else:
            raise ValueError(
                "Greedy packing could not fit 8 palettes. Simplify colors or split the sheet."
            )
    return palettes


def encode(tile):
    return bytes(
        sum(((tile[y * 8 + x] >> plane) & 1) << (7 - x) for x in range(8))
        for y in range(8)
        for plane in (0, 1)
    )


def _prepare(source, kind, flips, budget, prefix):
    from PIL import Image

    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", prefix):
        raise ValueError("Use a lowercase C prefix of at most 40 characters")
    source = Path(source)
    if kind not in ("bg", "obj") or not 1 <= budget <= 256:
        raise ValueError("Expected bg or obj and 1..256 tiles")
    with Image.open(source) as im:
        w, h = im.size
        if im.format != "PNG" or im.is_animated or w % 8 or h % 8 or max(w, h) > 256:
            raise ValueError("Expected a static PNG, multiples of 8, at most 256x256")
        pixels = im.convert("RGBA").load()
    obj = kind == "obj"
    tiles = []
    sets = []
    for y in range(0, h, 8):
        for x in range(0, w, 8):
            tile = []
            for j in range(y, y + 8):
                for i in range(x, x + 8):
                    r, g, b, a = pixels[i, j]
                    if a != 255 and not (obj and a == 0):
                        raise ValueError(f"Invalid alpha at pixel ({i},{j})")
                    tile.append(
                        (r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10) if a else None
                    )
            colors = frozenset(tile) - {None}
            if len(colors) > 4 - obj:
                raise ValueError(
                    f"Tile ({x // 8},{y // 8}) has {len(colors)} opaque colors, limit {4 - obj}"
                )
            sets.append(colors)
            tiles.append(tile)
    palettes = pack_palettes(sets, 4 - obj)
    slots = [([None] if obj else []) + sorted(p) for p in palettes]
    data = bytearray()
    ids = bytearray()
    attrs = bytearray()
    lookup = {}
    for tile, colors in zip(tiles, sets):
        pid = next(i for i, p in enumerate(palettes) if colors <= p)
        indices = [slots[pid].index(c) for c in tile]
        raw = encode(indices)
        if raw not in lookup:
            idx = len(data) // 16
            if idx >= budget:
                raise ValueError(f"Exceeded tile budget of {budget}")
            data.extend(raw)
            for mask, flag in (
                [(0, 0), (7, 32), (56, 64), (63, 96)] if flips else [(0, 0)]
            ):
                lookup.setdefault(
                    encode([indices[k ^ mask] for k in range(64)]), (idx, flag)
                )
        idx, flag = lookup[raw]
        ids.append(idx)
        attrs.append(pid | flag)
    words = [c or 0 for p in slots for c in p + [0] * (4 - len(p))]
    blobs = {
        "tiles": bytes(data),
        "map": bytes(ids),
        "attr": bytes(attrs),
        "pal": b"".join(c.to_bytes(2, "little") for c in words),
    }
    report = dict(
        schema_version=1,
        devkit=__version__,
        status="PASS",
        kind=kind,
        prefix=prefix,
        width_tiles=w // 8,
        height_tiles=h // 8,
        unique_tiles=len(data) // 16,
        input_tiles=len(tiles),
        saved_bytes=16 * len(tiles) - len(data),
        palettes=len(slots),
        tile_bytes=len(data),
        tile_budget=budget,
        flips=flips,
        input_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    return report, blobs, words


def audit(source, kind="bg", flips=True, budget=256, name="art"):
    return _prepare(source, kind, flips, budget, name)[0]


def export(source, output, kind="bg", flips=True, budget=256, name="art"):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory")
    report, blobs, words = _prepare(source, kind, flips, budget, name)
    macro = name.upper()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp) / "result"
        folder.mkdir()
        guard = f"GBC_{macro}_H"
        lines = [f"#ifndef {guard}", f"#define {guard}", "#include <stdint.h>"]
        for label, blob in blobs.items():
            (folder / (label + ".bin")).write_bytes(blob)
            values = words if label == "pal" else blob
            bits = 16 if label == "pal" else 8
            lines.append(f"static const uint{bits}_t {name}_{label}[] = {{")
            for i in range(0, len(values), 16):
                lines.append("    " + ",".join(map(str, values[i : i + 16])) + ",")
            lines.append("};")
        for key in ("width_tiles", "height_tiles", "unique_tiles", "palettes"):
            lines.append(f"#define {macro}_{key.upper()} {report[key]}")
        (folder / "art.h").write_text("\n".join(lines + ["#endif", ""]))
        (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        folder.rename(output)
    return report
