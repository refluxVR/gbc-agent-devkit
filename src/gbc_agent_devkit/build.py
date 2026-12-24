"""Bind emulator inputs to a single trusted Make run and audit its linker map."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .devkit import inspect_bytes


def digest(data):
    return hashlib.sha256(data).hexdigest()


def gbdk():
    return Path(os.environ.get("GBDK_HOME") or "/opt/gbdk").expanduser().resolve()


def _stamp(path):
    if path.is_symlink():
        raise ValueError("Generated files must not be symlinks")
    if path.exists():
        st = path.stat()
        return st.st_ino, st.st_mtime_ns, st.st_ctime_ns


def build(project=".", rom="game.gbc"):
    root = Path(project).resolve(strict=True)
    target = root / rom
    if target.suffix.lower() not in (
        ".gb",
        ".gbc",
    ) or not target.resolve().is_relative_to(root):
        raise ValueError("Select a .gb or .gbc output inside the project")
    files = {
        "rom": target,
        "sym": target.with_suffix(".sym"),
        "map": target.with_suffix(".map"),
    }
    manifest = target.with_suffix(".build.json")
    _stamp(manifest)
    if manifest.exists():
        previous = json.loads(manifest.read_bytes())
        if (
            not isinstance(previous, dict)
            or previous.get("format") != "gbc-agent-build/1"
        ):
            raise ValueError("Existing build manifest is not managed by this tool")
    before = {key: _stamp(path) for key, path in files.items()}
    # Do not bind leftover sidecars from an earlier link to a new ROM.
    result = subprocess.run(
        ["make", "-B"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=300,
        check=False,
    )
    if result.returncode:
        from .reporting import compiler_failure

        return compiler_failure(root, result.stdout)
    outputs = {}
    for key, path in files.items():
        stamp = _stamp(path)
        if stamp is None and key != "rom":
            continue
        if not path.resolve().is_relative_to(root) or stamp == before[key]:
            raise ValueError(f"Missing or stale {key} output after make -B")
        outputs[key] = path.read_bytes()
        if not outputs[key]:
            raise ValueError(f"Empty {key} output")
    meta = inspect_bytes(outputs["rom"])
    if meta["errors"]:
        raise ValueError(", ".join(meta["errors"]))
    header = gbdk() / "include/gbdk/version.h"
    version = (
        re.search(r"#define\s+__GBDK_VERSION\s+(\d+)", header.read_text())
        if header.is_file()
        else None
    )
    report = dict(
        format="gbc-agent-build/1",
        devkit=__version__,
        schema_version=1,
        configured_gbdk=version[1] if version else None,
        sha256={k: digest(v) for k, v in outputs.items()},
        rom_bytes=meta["bytes"],
        mapper=meta["mapper"],
        status="PASS",
    )
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / "manifest"
        temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        os.replace(temp, manifest)
    return report


def companion(rom, data, kind):
    """Use checked bytes directly. Never fall back to a same-named stale file."""
    path = Path(rom)
    manifest = path.with_suffix(".build.json")
    if not manifest.is_file():
        raise ValueError("Run gbc-agent build to bind the ROM and linker outputs")
    record = json.loads(manifest.read_bytes())
    if not isinstance(record, dict) or record.get("format") != "gbc-agent-build/1":
        raise ValueError("Invalid build manifest")
    hashes = record.get("sha256")
    if not isinstance(hashes, dict) or hashes.get("rom") != digest(data):
        raise ValueError("ROM does not match build manifest")
    sidecar = path.with_suffix("." + kind)
    if kind not in hashes or not sidecar.is_file() or sidecar.is_symlink():
        raise ValueError(f"Missing {kind} for this build")
    raw = sidecar.read_bytes()
    if digest(raw) != hashes[kind]:
        raise ValueError(f"Stale {kind} file. Rebuild before verification.")
    return raw


def _regions(data):
    try:
        rows = json.loads(data)["banks"]
        regions = {}
        for row in rows:
            name, size, used = row["name"], int(row["size"]), int(row["used"])
            if (
                not isinstance(name, str)
                or not re.fullmatch(r"[A-Za-z0-9_]+", name)
                or name in regions
                or size <= 0
                or used < 0
            ):
                raise ValueError
            regions[name] = dict(
                size=size,
                used=used,
                free=size - used,
                percent=round(used * 100 / size, 3),
            )
        if not regions:
            raise ValueError
        return regions
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("Invalid or empty romusage JSON") from exc


def _budget(source, limits, reserve_kib, fill, packing):
    path = Path(source)
    rom = None
    if path.suffix == ".map":
        raw = path.read_bytes()
    elif path.suffix in (".gb", ".gbc"):
        rom = path.read_bytes()
        raw = companion(path, rom, "map")
    else:
        raise ValueError("Expected a linker .map or a built .gbc/.gb ROM")
    tool = gbdk() / "bin/romusage"
    if not tool.is_file():
        raise NotImplementedError("Set GBDK_HOME to a toolkit with romusage")
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "input.map").write_bytes(raw)
        proc = subprocess.run(
            [tool, "input.map", "-sJ", "-Q", "-R"],
            cwd=folder,
            capture_output=True,
            timeout=30,
            check=False,
        )
    if proc.returncode:
        raise ValueError("romusage rejected the map. Inspect linker warnings locally.")
    regions = _regions(proc.stdout)
    errors = [f"{k} overflow" for k, v in regions.items() if v["used"] > v["size"]]
    warnings = []
    if rom and len(rom) > 4 * 1024 * 1024 and 0x19 <= rom[0x147] <= 0x1E:
        warnings.append(
            "MBC5 above 4 MiB requires 9-bit bank handling. Check toolchain and hardware."
        )
    for name, pct in limits.items():
        if name not in regions:
            raise ValueError(f"Region missing from linker map: {name}")
        entry = regions[name]
        if entry["used"] * 100 > pct * entry["size"]:
            errors.append(f"{name} exceeds {pct}%")
    from .cartridge import reserve

    if rom is None and (reserve_kib or packing):
        raise ValueError("Reserve and packing checks need a bound ROM")
    tail = reserve(rom, reserve_kib, fill) if rom is not None else None
    if tail and tail["non_fill_banks"]:
        errors.append("Reserved tail contains non-fill bytes")
    rom_usage = {
        int(k[4:]): v["used"]
        for k, v in regions.items()
        if re.fullmatch(r"ROM_[0-9]+", k)
    }
    summary = dict(
        capacity_bytes=len(rom) if rom is not None else None,
        linked_rom_bytes=sum(rom_usage.values()) if rom_usage else None,
        highest_used_bank=max((i for i, n in rom_usage.items() if n), default=None),
        reserve=tail,
        packing=_packing(packing, rom) if packing else None,
    )
    return dict(
        **summary,
        source="romusage:map",
        map_sha256=digest(raw),
        rom_sha256=digest(rom) if rom else None,
        scope="Static linker areas only. Omitted areas and runtime peaks are unknown.",
        regions=regions,
        limits=limits,
        warnings=warnings,
        errors=errors,
    )


def _packing(path, rom):
    """Optional project accounting. Never infer asset savings from ROM padding."""
    data = json.loads(Path(path).read_bytes())
    parts = ("tiles", "indices", "commands", "alignment")
    fields = (*parts, "decoder_buffer")
    if (
        not isinstance(data, dict)
        or set(data) != {"rom_sha256", *fields}
        or data["rom_sha256"] != digest(rom)
    ):
        raise ValueError("Packing breakdown missing fields or bound to another ROM")
    if any(type(data[k]) is not int or data[k] < 0 for k in fields):
        raise ValueError("Expected nonnegative packing byte counts")
    total = sum(data[k] for k in parts)
    if total > len(rom):
        raise ValueError("Packed data exceeds ROM capacity")
    return {**{k: data[k] for k in fields}, "stored_bytes": total}


def _delta(now, old):
    return now - old if now is not None and old is not None else None


def budget(
    source,
    limits,
    *,
    compare=None,
    reserve_kib=0,
    fill=255,
    packing=None,
    baseline_packing=None,
    max_rom_kib=None,
):
    if baseline_packing and not compare:
        raise ValueError("Baseline packing requires --compare")
    current = _budget(source, limits, reserve_kib, fill, packing)
    from .cartridge import capacity

    capacity(current, current["capacity_bytes"], max_rom_kib)
    if compare is None:
        return current
    old = _budget(compare, {}, reserve_kib, fill, baseline_packing)
    current["baseline"] = old
    a, b = current["regions"], old["regions"]
    current["delta"] = {
        "capacity_bytes": _delta(current["capacity_bytes"], old["capacity_bytes"]),
        "linked_rom_bytes": _delta(
            current["linked_rom_bytes"], old["linked_rom_bytes"]
        ),
        "regions_used": {
            k: _delta(a.get(k, {}).get("used"), b.get(k, {}).get("used"))
            for k in sorted(a.keys() | b.keys())
        },
        "packing_bytes": {
            k: v - old["packing"][k] for k, v in current["packing"].items()
        }
        if current["packing"] and old["packing"]
        else None,
    }
    current["warnings"].extend("Baseline: " + w for w in old["warnings"])
    current["errors"].extend("Baseline: " + e for e in old["errors"])
    return current
