"""Resolve explicit CPU addresses or unambiguous fixed-WRAM GBDK symbols."""

import re

ADDRESS = re.compile(r"0x[0-9a-fA-F]{4}")
LABEL = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
SYMBOL = re.compile(r"([0-9a-fA-F]+):([0-9a-fA-F]{4})\s+(\S+)")
MAXIMUM = {"u8": 255, "u16_le": 65535}


def condition(key, value):
    if not (ADDRESS.fullmatch(key) or LABEL.fullmatch(key)):
        raise ValueError("Expected hex address or C symbol")
    if type(value) is int:
        value = {"eq": value}
    if not isinstance(value, dict) or value.keys() - {
        "type",
        "eq",
        "gt",
        "lt",
        "gte",
        "lte",
    }:
        raise ValueError("Invalid memory comparison")
    dtype = value.get("type", "u8")
    if (
        not isinstance(dtype, str)
        or dtype not in MAXIMUM
        or not value.keys() - {"type"}
    ):
        raise ValueError("Specify a comparison for u8 or u16_le")
    maximum = MAXIMUM[dtype]
    for op, n in value.items():
        if op != "type" and (type(n) is not int or not 0 <= n <= maximum):
            raise ValueError(f"Out of range for {dtype}")
    lo = max(value.get("eq", 0), value.get("gte", 0), value.get("gt", -1) + 1)
    hi = min(
        value.get("eq", maximum),
        value.get("lte", maximum),
        value.get("lt", maximum + 1) - 1,
    )
    if lo > hi:
        raise ValueError("Empty memory comparison range")
    if ADDRESS.fullmatch(key) and dtype == "u16_le" and int(key, 16) == 65535:
        raise ValueError("Read exceeds address space")
    return dtype, lo, hi


def resolve(routes, raw):
    """Resolve only referenced labels. Duplicate names must never silently win."""
    wanted = {
        k
        for r in routes
        for s in r["steps"]
        for k in s.get("check", {}).get("memory", {})
        if not ADDRESS.fullmatch(k)
    }
    addresses = {}
    for line in raw.decode("utf8").splitlines():
        match = SYMBOL.fullmatch(line.partition(";")[0].strip())
        if not match or match[3] not in wanted:
            continue
        key = match[3]
        bank, addr = int(match[1], 16), int(match[2], 16)
        if key in addresses:
            raise ValueError(f"Ambiguous symbol {key}")
        if bank or not 0xC000 <= addr < 0xD000:
            raise ValueError(f"Symbol {key} is outside fixed WRAM bank 0")
        addresses[key] = addr
    if wanted - addresses.keys():
        raise ValueError("Missing symbol: " + sorted(wanted - addresses.keys())[0])
    return addresses


def read(memory, key, spec, symbols):
    dtype, lo, hi = condition(key, spec)
    addr = int(key, 16) if ADDRESS.fullmatch(key) else symbols[key]
    if dtype == "u16_le" and key in symbols and addr == 0xCFFF:
        raise ValueError("Symbol read crosses WRAM bank boundary")
    value = memory[addr]
    if dtype == "u16_le":
        value |= memory[addr + 1] << 8
    return value, lo, hi
