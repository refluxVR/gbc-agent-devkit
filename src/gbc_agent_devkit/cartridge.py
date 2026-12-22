"""Offline cartridge checks. Never open a device or write to either input."""

import hashlib
from pathlib import Path

from .devkit import inspect_bytes

BANK = 16384


def cart_check(rom, readback=None, reserve_kib=0, fill=255):
    if not Path(rom).is_file() or (
        readback is not None and not Path(readback).is_file()
    ):
        raise ValueError("ROM and optional readback must be regular files")
    data = Path(rom).read_bytes()
    report = inspect_bytes(data)
    count = (len(data) + BANK - 1) // BANK
    report["banks"] = count
    report["readback"] = report["reserve"] = None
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
        report["reserve"] = {"kib": reserve_kib, "fill": fill, "non_fill_banks": dirty}
        if dirty:
            report["errors"].append("Reserved tail contains non-fill bytes")
    if readback is not None:
        source = Path(readback)
        if source.samefile(rom):
            raise ValueError("Provide a separate readback file")
        digest = hashlib.sha256()
        different = []
        first = None
        size = 0
        with source.open("rb") as dump:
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
        report["readback"] = {
            "bytes": size,
            "sha256": digest.hexdigest(),
            "different_banks": different,
            "first_offset": first,
        }
        if different:
            report["errors"].append("Readback differs from ROM")
    return report
