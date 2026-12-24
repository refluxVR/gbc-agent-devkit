"""Targeted GBDK 4.6 conversion and explicit scene allocation checks."""

import json
import re
import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .build import digest, gbdk


def _preflight(raw, kind, height, width, frame_height):
    from io import BytesIO

    from PIL import Image

    with Image.open(BytesIO(raw)) as image:
        w, h = image.size
        if (
            image.format != "PNG"
            or image.is_animated
            or max(w, h) > 2048
            or w % 8
            or h % height
        ):
            raise ValueError("Expected a static aligned PNG up to 2048 pixels per side")
        im = image.convert("RGBA")
    if (
        not (1 <= width <= w and 1 <= frame_height <= h)
        or width % 8
        or frame_height % height
        or w % width
        or h % frame_height
    ):
        raise ValueError("Metasprite frames must align and divide the sheet")
    obj = kind == "obj"
    if obj and im.getpixel((0, 0))[3] != 0:
        raise ValueError("Use a transparent top-left pixel for this OBJ conversion")
    for y in range(0, h, height):
        for x in range(0, w, 8):
            colors = set()
            for rgb_a in im.crop((x, y, x + 8, y + height)).getdata():
                if rgb_a[3] == 0 and obj:
                    continue
                if rgb_a[3] != 255:
                    raise ValueError(f"Invalid alpha in cell at {x},{y}")
                colors.add(rgb_a[:3])
            if len(colors) > 4 - obj:
                raise ValueError(f"Too many colors in cell at {x},{y}")
    return im


def convert(source, output, kind, name, budget, flips, frame=None, height=None):
    tool = gbdk() / "bin/png2asset"
    if not tool.is_file():
        raise NotImplementedError("Install GBDK with png2asset")
    target = Path(output)
    if target.exists() or target.is_symlink():
        raise ValueError("Choose a new output directory")
    if not re.fullmatch("[a-z][a-z0-9_]{0,39}", name) or not 1 <= budget <= 256:
        raise ValueError("Use a lowercase C prefix and a 1..256 tile budget")
    if kind == "bg" and (height or frame):
        raise ValueError("Frame options require --kind obj")
    height = height or (16 if kind == "obj" else 8)
    raw = Path(source).read_bytes()
    im = _preflight(raw, kind, height, *(frame or [8, height]))
    args = [str(tool), "input.png", "-o", name + ".c"]
    if kind == "obj":
        w, h = frame or im.size
        args.extend([f"-spr8x{height}", "-sw", str(w), "-sh", str(h)])
    else:
        args.extend(["-map", "-use_map_attributes"])
    if not flips:
        args.append("-noflip")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as d:
        stage = Path(d) / "output"
        stage.mkdir()
        # Strip metadata and normalize invisible pixels before invoking GBDK.
        im.info.clear()
        if kind == "obj":
            im.paste((0, 0, 0, 0), mask=im.getchannel("A").point(lambda a: 255 - a))
        im.save(stage / "input.png")
        p = subprocess.run(args, cwd=stage, capture_output=True, timeout=60)
        if p.returncode:
            raise ValueError("png2asset rejected the sheet")
        header = (stage / (name + ".h")).read_text()

        def field(key):
            match = re.search(rf"^#define {name}_{key} (\d+)$", header, re.M)
            if not match:
                raise ValueError("Unknown png2asset header format")
            return int(match[1])

        tiles, pals = field("TILE_COUNT"), field("PALETTE_COUNT")
        if not 1 <= tiles <= budget or not 1 <= pals <= 8:
            raise ValueError(
                f"png2asset produced {tiles} tiles and {pals} palettes outside budget"
            )
        if height == 16 and tiles % 2:
            raise ValueError("Unpaired 8x16 tiles")
        (stage / "input.png").unlink()
        hashes = {
            f.name: digest(f.read_bytes())
            for f in (stage / (name + ".c"), stage / (name + ".h"))
        }
        report = dict(
            schema_version=1,
            devkit=__version__,
            status="PASS",
            source="png2asset",
            prefix=name,
            kind=kind,
            unique_tiles=tiles,
            tile_bytes=tiles * 16,
            palettes=pals,
            cell_height=height,
            frame_size=list(frame or im.size) if kind == "obj" else None,
            input_sha256=digest(raw),
            outputs=hashes,
        )
        (stage / "report.json").write_text(json.dumps(report, indent=2))
        stage.rename(target)
    return report


def scene(plan):
    """Tile offsets are physical 16-byte slots relative to VRAM 0x8000."""
    plan = Path(plan)
    rows = json.loads(plan.read_bytes())
    if not isinstance(rows, list) or not 1 <= len(rows) <= 512:
        raise ValueError("Expected a list of 1..512 scene placements")
    tiles = [{}, {}]
    palettes = {"obj": {}, "bg": {}}
    heights = set()
    errors = []
    for i, row in enumerate(rows, 1):
        if (
            not isinstance(row, dict)
            or set(row) != {"report", "bank", "tile", "palette"}
            or not isinstance(row["report"], str)
        ):
            raise ValueError("Expected report, bank, tile and palette per placement")
        path = (plan.parent / row["report"]).resolve()
        if not path.is_relative_to(plan.parent.resolve()):
            raise ValueError("Keep sheet reports inside the scene folder")
        r = json.loads(path.read_bytes())
        if (
            not isinstance(r, dict)
            or r.get("status") != "PASS"
            or r.get("kind") not in ("bg", "obj")
        ):
            raise ValueError("Invalid asset report")
        if r.get("source") == "png2asset":
            prefix = r.get("prefix")
            outputs = r.get("outputs")
            if (
                not isinstance(prefix, str)
                or not re.fullmatch("[a-z][a-z0-9_]{0,39}", prefix)
                or not isinstance(outputs, dict)
                or set(outputs) != {prefix + ".c", prefix + ".h"}
            ):
                raise ValueError("Invalid png2asset output manifest")
            for filename, expected in outputs.items():
                asset = path.parent / filename
                if (
                    asset.is_symlink()
                    or not asset.is_file()
                    or digest(asset.read_bytes()) != expected
                ):
                    raise ValueError(f"Missing or stale generated files for sheet {i}")
        kind = r["kind"]
        bank, tile, pal = row["bank"], row["tile"], row["palette"]
        n, m = r.get("unique_tiles"), r.get("palettes")
        if (
            any(type(v) is not int for v in [bank, tile, pal, n, m])
            or bank not in (0, 1)
            or not 1 <= n <= 256
            or not 1 <= m <= 8
        ):
            raise ValueError("Invalid VRAM bank or allocation")
        if kind == "obj":
            height = r.get("cell_height", 8)
            if height not in (8, 16):
                raise ValueError("Invalid sprite height")
            heights.add(height)
            if height == 16 and (tile % 2 or n % 2):
                errors.append(f"Sheet {i} needs even tile pairs")
        for slots, start, count, limit, label in (
            (tiles[bank], tile, n, 256 if kind == "obj" else 384, "tiles"),
            (palettes[kind], pal, m, 8, "palettes"),
        ):
            if start < 0 or start + count > limit:
                errors.append(f"Sheet {i} exceeds {label} range")
                continue
            conflicts = {slots[j] for j in range(start, start + count) if j in slots}
            for other in sorted(conflicts):
                errors.append(f"Sheets {other} and {i} overlap {label}")
            slots.update({j: i for j in range(start, start + count)})
    if len(heights) > 1:
        errors.append("Mixed hardware OBJ heights in one scene")
    return dict(
        sheets=len(rows),
        vram_tiles=[len(t) for t in tiles],
        palettes={k: len(p) for k, p in palettes.items()},
        errors=errors,
        scope="Declared simultaneous physical allocations only",
    )
