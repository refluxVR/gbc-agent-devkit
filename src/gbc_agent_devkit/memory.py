"""Resolve explicit CPU addresses or unambiguous RAM GBDK symbols."""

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
        "bank",
        "type",
        "eq",
        "gt",
        "lt",
        "gte",
        "lte",
    }:
        raise ValueError("Invalid memory comparison")
    if "bank" in value and (
        type(value["bank"]) is not int or not 1 <= value["bank"] <= 7
    ):
        raise ValueError("Expected a WRAM bank from 1 to 7")
    dtype = value.get("type", "u8")
    if (
        not isinstance(dtype, str)
        or dtype not in MAXIMUM
        or not value.keys() - {"type", "bank"}
    ):
        raise ValueError("Specify a comparison for u8 or u16_le")
    maximum = MAXIMUM[dtype]
    for op, n in value.items():
        if op not in ("type", "bank") and (type(n) is not int or not 0 <= n <= maximum):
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


def references(routes):
    for route in routes:
        for step in route["steps"]:
            yield from step.get("check", {}).get("memory", {}).items()
            cadence = step.get("watch", {}).get("cadence", {})
            for field in ("symbol", "vblank", "pause", "ly"):
                if field in cadence:
                    yield cadence[field], {}


def resolve(routes, raw):
    """Resolve only referenced labels. Duplicate names must never silently win."""
    wanted = {k for k, _ in references(routes) if not ADDRESS.fullmatch(k)}
    addresses = {}
    for line in raw.decode("utf8").splitlines():
        match = SYMBOL.fullmatch(line.partition(";")[0].strip())
        if not match or match[3] not in wanted:
            continue
        key = match[3]
        bank, addr = int(match[1], 16), int(match[2], 16)
        if key in addresses:
            raise ValueError(f"Ambiguous symbol {key}")
        if 0xD000 <= addr <= 0xDFFF and bank <= 7:
            if bank == 0 and any(
                k == key and not (isinstance(v, dict) and "bank" in v)
                for k, v in references(routes)
            ):
                raise ValueError(f"Symbol {key} needs an explicit WRAM bank")
            addresses[key] = (bank, addr)
        elif not bank and (0xC000 <= addr <= 0xCFFF or 0xFF80 <= addr <= 0xFFFE):
            addresses[key] = addr
        else:
            raise ValueError(f"Unsupported bank or address for {key}")
    if wanted - addresses.keys():
        raise ValueError("Missing symbol: " + sorted(wanted - addresses.keys())[0])
    return addresses


def read(memory, key, spec, symbols):
    dtype, lo, hi = condition(key, spec)
    addr = int(key, 16) if ADDRESS.fullmatch(key) else symbols[key]
    bank = spec.get("bank") if isinstance(spec, dict) else None
    if isinstance(addr, tuple):
        linked, addr = addr
        if linked and bank and bank != linked:
            raise ValueError(f"Conflicting WRAM bank for {key}")
        bank = linked or bank
    if bank is not None:
        if not 0xD000 <= addr <= 0xDFFF:
            raise ValueError("Bank applies only to switchable WRAM")
        active = (memory[0xFF70] & 7) or 1
        if active != bank:
            raise ValueError(f"{key} needs WRAM bank {bank}, active bank {active}")
    if dtype == "u16_le" and addr in (0xCFFF, 0xDFFF, 0xFFFE):
        raise ValueError("Read crosses a RAM boundary")
    value = memory[addr]
    if dtype == "u16_le":
        value |= memory[addr + 1] << 8
    return value, lo, hi
