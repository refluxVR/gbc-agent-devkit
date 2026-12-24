"""Exercise real MBC5 latch transitions and mapped memory in synthetic CGB ROMs."""

import json
import tempfile
from pathlib import Path

from paired import run


def build(root, name, source, flags=""):
    game = root / name
    game.mkdir()
    (game / "main.c").write_text("#include <gb/gb.h>\n#include <stdint.h>\n" + source)
    (game / "Makefile").write_text(
        'all:\n\t"$(GBDK_HOME)/bin/lcc" -Wl-m -Wl-j -Wm-yS -Wm-yC '
        + flags
        + " -o game.gbc main.c\n"
    )
    run(root, "build", "--project", name)
    return game / "game.gbc"


def banking(root):
    banks = [1, 255, 256, 257, 511, 1, 256, 255]
    tags = {0: 17, 1: 31, 255: 55, 256: 66, 257: 77, 511: 88}
    want = [tags[b] for b in banks]
    checks = {hex(0xC800 + i): n for i, n in enumerate(want)}
    (root / "banks.json").write_text(
        json.dumps(
            [dict(name="switch", steps=[dict(frames=150, check=dict(memory=checks))])]
        )
    )
    for wide in (True, False):
        label = "wide" if wide else "narrow"
        macro = "SWITCH_ROM_MBC5_8M" if wide else "SWITCH_ROM_MBC5"
        code = """void main(void) {
            volatile uint16_t b;
            volatile uint8_t *tag=(volatile uint8_t *)0x7100;
            volatile uint8_t *out=(volatile uint8_t *)0xc800;
        """
        for i, b in enumerate(banks):
            code += f"b={b}; {macro}(b); out[{i}]=*tag;\n"
        code += "while(1) vsync(); }"
        link = build(root, label, code, "-Wm-yt0x19 -Wm-yo512")
        assert link.stat().st_size == 8388608
        limit = run(root, "budget", link, "--max-rom-kib", "4096", "--brief", code=1)
        assert limit["max_rom_kib"] == 4096 and limit["warnings"]
        # A standalone copy gets test tags in empty space. Never reuse linker
        # metadata for the modified image. Recompute its global checksum.
        data = bytearray(link.read_bytes())
        for bank, value in tags.items():
            offset = bank * 16384 + 0x3100
            assert data[offset] in (0, 255)
            data[offset] = value
        data[334:336] = bytes(2)
        data[334:336] = (sum(data) % 65536).to_bytes(2, "big")
        rom = root / (label + ".gbc")
        rom.write_bytes(data)
        run(root, "cart-check", rom, "--max-rom-kib", "8192")
        run(root, "cart-check", rom, "--max-rom-kib", "4096", "--brief", code=1)
        result = run(
            root,
            "qa",
            rom,
            "banks.json",
            "--require-assertions",
            "--brief",
            code=0 if wide else 1,
        )
        route = json.loads((root / result["report"]).read_text())["routes"][0]
        observed = route["checkpoints"][0]["memory"]
        values = [observed[k] for k in checks]
        assert values == [tags[b if wide else b & 255] for b in banks], values
        print(label, banks, "->", values, result["status"])
    diff = run(
        root,
        "qa",
        "narrow.gbc",
        "banks.json",
        "--compare",
        "wide.gbc",
        "--brief",
        code=1,
    )
    assert diff["first_diff"]["memory"] == dict(
        frame=150, key="0xc802", expected=66, actual=17
    )
    assert diff["diff_frames"] == dict(rgb=0, oam=0, memory=1)
    small = build(
        root, "small", "void main(void){while(1) vsync();}", "-Wm-yt0x19 -Wm-yo256"
    )
    for cmd in ("budget", "cart-check"):
        run(root, cmd, small, "--max-rom-kib", "4096", "--brief")
        run(root, cmd, small, "--max-rom-kib", "4095", "--brief", code=1)
        run(root, cmd, small, "--max-rom-kib", "0", code=2)
    run(root, "budget", small.with_suffix(".map"), "--max-rom-kib", "4096", code=2)
    run(root, "budget", small, "--compare", link, "--max-rom-kib", "4096")
    print(
        "PASS: 8-bit alias detected, 9-bit latches, 255/256, 511, restoration, capacity"
    )


def mapped(root):
    for n in (0, 3):
        rom = build(
            root,
            "ram" + str(n),
            """
volatile uint8_t __at (0xFFB0) hot;
volatile uint16_t __at (0xFFB1) wide;
volatile uint8_t __at (0xD100) page;
void main(void) {
    hot=42; wide=0x1234;
    SVBK_REG=1; page=13; SVBK_REG=3; page=39;
    SVBK_REG="""
            + str(n)
            + """;
    while(1) vsync();
}""",
        )
        bank = n or 1
        mem = {
            "_hot": 42,
            "_wide": {"type": "u16_le", "eq": 0x1234},
            "_page": {"bank": bank, "eq": bank * 13},
        }

        def qa(code):
            (root / "ram.json").write_text(
                json.dumps(
                    [
                        {
                            "name": "mapped",
                            "steps": [{"frames": 150, "check": {"memory": mem}}],
                        }
                    ]
                )
            )
            return run(root, "qa", rom, "ram.json", "--brief", code=code)

        qa(0)
        mem["_page"]["bank"] = 1 if n else 3
        assert "active bank" in qa(2)["errors"][0]
        mem["_page"] = 13
        assert "explicit" in qa(2)["errors"][0]
    print(
        "PASS: HRAM u8 and u16, SVBK 0 maps to 1, bank 3, wrong and absent bank rejected"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as d:
        banking(Path(d))
        mapped(Path(d))
