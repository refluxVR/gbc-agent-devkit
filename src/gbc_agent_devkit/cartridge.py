"""Offline cartridge checks. Never open a device or write to either input."""

import hashlib
import re
import zipfile
import zlib
from pathlib import Path

from .devkit import inspect_bytes

BANK = 16384


def capacity(report, size, limit):
    if limit is None:
        return
    if type(limit) is not int or limit < 1:
        raise ValueError("Expected positive --max-rom-kib")
    if size is None:
        raise ValueError("A ROM is required for --max-rom-kib")
    report["max_rom_kib"] = limit
    if size > limit * 1024:
        report["errors"].append(f"ROM size {size} bytes exceeds {limit} KiB")


def reserve(data, reserve_kib, fill):
    count = (len(data) + BANK - 1) // BANK
    if type(fill) is not int or not 0 <= fill <= 255:
        raise ValueError("fill must be a byte")
    if (
        type(reserve_kib) is not int
        or reserve_kib % 16
        or not 0 <= reserve_kib * 1024 < len(data)
    ):
        raise ValueError("reserve_kib must be a multiple of 16 smaller than the ROM")
    if reserve_kib:
        start = len(data) - reserve_kib * 1024
        dirty = []
        for bank in range(start // BANK, count):
            block = data[max(start, bank * BANK) : (bank + 1) * BANK]
            if block.count(fill) != len(block):
                dirty.append(bank)
        return {"kib": reserve_kib, "fill": fill, "non_fill_banks": dirty}
    return None


def _compare(data, dump):
    count = (len(data) + BANK - 1) // BANK
    digest = hashlib.sha256()
    different = []
    first = None
    size = 0
    for bank, block in enumerate(iter(lambda: dump.read(BANK), b"")):
        size += len(block)
        digest.update(block)
        ref = data[bank * BANK : (bank + 1) * BANK]
        if ref != block:
            different.append(bank)
            if first is None:
                first = bank * BANK + next(
                    (i for i, (a, b) in enumerate(zip(ref, block)) if a != b),
                    min(len(ref), len(block)),
                )
    if size < len(data):
        different.extend(range((size + BANK - 1) // BANK, count))
        if first is None:
            first = size
    return {
        "bytes": size,
        "sha256": digest.hexdigest(),
        "different_banks": different,
        "first_offset": first,
    }


def _release(data, path, member):
    if member is None:
        with path.open("rb") as stream:
            return _compare(data, stream)
    try:
        with zipfile.ZipFile(path) as archive:
            matches = [m for m in archive.infolist() if m.filename == member]
            if len(matches) != 1 or matches[0].is_dir() or matches[0].flag_bits & 1:
                raise ValueError("Choose exactly one unencrypted ROM member")
            if matches[0].file_size > 8 * 1024 * 1024:
                raise ValueError("Release ROM member exceeds 8 MiB")
            with archive.open(matches[0]) as stream:
                return _compare(data, stream)
    except (zipfile.BadZipFile, EOFError, zlib.error) as exc:
        raise ValueError("Invalid release archive") from exc


def cart_check(
    rom,
    readback=None,
    reserve_kib=0,
    fill=255,
    *,
    release=None,
    member=None,
    expected_sha256=None,
    max_rom_kib=None,
):
    if not Path(rom).is_file():
        raise ValueError("Select a regular ROM file")
    if member is not None and (not member or not release):
        raise ValueError("Specify --release ZIP with --member NAME")
    if expected_sha256 is not None and not re.fullmatch(
        "[a-fA-F0-9]{64}", expected_sha256
    ):
        raise ValueError("Expected a 64 character SHA-256")
    data = Path(rom).read_bytes()
    report = inspect_bytes(data)
    capacity(report, len(data), max_rom_kib)
    report.update(
        banks=(len(data) + BANK - 1) // BANK,
        readback=None,
        release=None,
        reserve=reserve(data, reserve_kib, fill),
        approved_digest_match=None,
    )
    if expected_sha256 is not None:
        report["approved_digest_match"] = report["sha256"] == expected_sha256.lower()
        if not report["approved_digest_match"]:
            report["errors"].append("ROM differs from approved digest")
    if report["reserve"] and report["reserve"]["non_fill_banks"]:
        report["errors"].append("Reserved tail contains non-fill bytes")
    for role, path in (("release", release), ("readback", readback)):
        if path is None:
            continue
        source = Path(path)
        if not source.is_file() or source.samefile(rom):
            raise ValueError("Use a separate regular file for comparison")
        if role == "readback" and release and source.samefile(release):
            raise ValueError("Readback and release must be independent files")
        result = _release(data, source, member if role == "release" else None)
        report[role] = result
        if result["different_banks"]:
            report["errors"].append(role.capitalize() + " differs from ROM")
    return report
