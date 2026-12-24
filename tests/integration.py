"""Exercise the installed CLI, real GBDK ROMs and PyBoy in disposable projects."""

import json
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image

DOCS = Path(__file__).resolve().parents[1] / "docs"


def cli(root, *args, code=0):
    p = subprocess.run(["gbc-agent", *args], cwd=root, capture_output=True)
    assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
    result = json.loads(p.stdout)
    assert result["schema_version"] == 1
    return result


def run(root):
    cli(root, "init", "Demo")
    game = root / "Demo"
    assert cli(game, "doctor")["pyboy"]
    cli(game, "build")
    assert cli(game, "inspect", "game.gbc")["global_checksum_ok"]
    trace = cli(
        game,
        "test",
        "game.gbc",
        "--frames",
        "222",
        "--inputs",
        "none:150,right:30,none:6,left:30,none:6",
    )
    assert trace["status"] == "CAPTURED"

    def position(path):
        with Image.open(game / path) as im:
            return min(
                x
                for x in range(160)
                for y in range(144)
                if im.getpixel((x, y)) != im.getpixel((0, 0))
            )

    a, _, b, _, c = map(position, trace["screenshots"])
    assert b - a == 30 and c == a
    shutil.copyfile(game / "game.gbc", game / "dump.gbc")
    cart = cli(game, "cart-check", "game.gbc", "--readback", "dump.gbc")
    assert cart["readback"]["sha256"] == cart["sha256"]
    plan = game / "routes.json"
    shutil.copyfile(DOCS / "qa-basic.json", plan)
    args = ("qa", "game.gbc", "routes.json")
    run = cli(game, *args)
    assert run["passed"] == run["captured"] == 1
    missing = cli(
        game,
        *args,
        "--require-route",
        "absent",
        "--require-route",
        "move and return",
        code=1,
    )
    assert missing["required_routes"] == {
        "absent": "NOT_RUN",
        "move and return": "PASS",
    }
    assert cli(game, *args, "--require-assertions", code=1)["captured"] == 1
    report = json.loads((game / run["report"]).read_bytes())
    routes = json.loads(plan.read_bytes())
    plan.write_text(json.dumps(routes[1:]))
    assert cli(game, *args)["status"] == "CAPTURED"
    routes[1]["steps"][0]["check"]["rgb_sha256"] = report["routes"][1]["checkpoints"][
        0
    ]["rgb_sha256"]
    routes[0]["steps"][0]["check"]["memory"]["0xfe01"] = 0
    plan.write_text(json.dumps(routes))
    rerun = cli(game, *args, code=1)
    assert rerun["failed"] == rerun["passed"] == 1 and rerun["report"] != run["report"]
    routes[1]["steps"][0]["check"]["rgb_sha256"] = "0" * 64
    plan.write_text(json.dumps(routes))
    assert cli(game, *args, code=1)["failed"] == 2
    print("PASS: motion, readback, capture-only, strict gate and negative assertions")
    symbol_test(game)
    art_test(game)


def symbol_test(game):
    args = ("qa", "game.gbc", DOCS / "qa-symbols.json", "--require-assertions")
    assert cli(game, *args)["passed"] == 1
    budget = cli(game, "budget", "game.gbc", "--max", "ROM_0=90")
    assert budget["regions"]["ROM_0"]["size"] == 16384
    assert cli(game, "budget", "game.map", "--max", "ROM_0=0", code=1)["errors"]
    assert (
        cli(game, "budget", "game.gbc", "--max", "OTHER=90", code=2)["status"]
        == "ERROR"
    )
    src = game / "src/main.c"
    saved = {ext: (game / f"game.{ext}").read_bytes() for ext in ("gbc", "sym", "map")}
    src.write_text(
        src.read_text().replace(
            "volatile uint8_t player_x;",
            "volatile uint8_t padding[17]; volatile uint8_t player_x;",
        )
    )
    cli(game, "build")
    assert cli(game, *args)["passed"] == 1
    after = cli(game, "budget", "game.gbc")
    assert (
        after["regions"]["WRAM_LO"]["used"] - budget["regions"]["WRAM_LO"]["used"] == 17
    )

    def addr(raw):
        return next(
            line.split()[0] for line in raw.splitlines() if line.endswith(b" _player_x")
        )

    assert addr(saved["sym"]) != addr((game / "game.sym").read_bytes())
    for ext, old in saved.items():
        path = game / f"game.{ext}"
        fresh = path.read_bytes()
        path.write_bytes(old)
        check = ("budget", "game.gbc") if ext == "map" else args
        assert cli(game, *check, code=2)["status"] == "ERROR"
        path.write_bytes(fresh)
    src.write_text(
        src.read_text()
        .replace(
            "volatile uint8_t player_x;",
            "volatile uint8_t player_x; volatile uint16_t score;",
        )
        .replace("player_x=x;", "score=0x1234; player_x=x;")
    )
    cli(game, "build")
    score_plan = [
        {
            "name": "score",
            "steps": [
                {
                    "frames": 150,
                    "check": {"memory": {"_score": {"type": "u16_le", "eq": 4660}}},
                }
            ],
        }
    ]
    (game / "score.json").write_text(json.dumps(score_plan))
    assert cli(game, "qa", "game.gbc", "score.json")["passed"] == 1
    src.write_text(src.read_text().replace("x++;", "x+=0;"))
    cli(game, "build")
    assert cli(game, *args, code=1)["failed"] == 1
    print(
        "PASS: address drift, +17 WRAM bytes, stale ROM/symbol/map, disabled right input"
    )


def art_test(game):
    # Four orientations of a test pattern with two disjoint palettes.
    im = Image.new("RGB", (160, 144))
    for y in range(144):
        for x in range(160):
            u = x % 8 if x // 8 % 2 == 0 else 7 - x % 8
            v = y % 8 if y // 8 % 2 == 0 else 7 - y % 8
            im.putpixel(
                (x, y), (80 if x < 80 else 208, 64 * (int(u < 3) + 2 * int(v < 2)), 32)
            )
    im.save(game / "test.png")
    audit = cli(game, "assets", "test.png", "--audit")
    assert not (game / "art").exists()
    report = cli(game, "assets", "test.png", "--out", "art")
    assert audit == report
    assert report["unique_tiles"] == 1 and report["palettes"] == 2
    badge = Image.new("RGB", (8, 8), (16, 96, 72))
    badge.save(game / "badge.png")
    cli(game, "assets", "badge.png", "--out", "icon", "--name", "icon")
    (game / "src/main.c").write_text("""#include <gb/gb.h>
#include <gb/cgb.h>
#include "../art/art.h"
#include "../icon/art.h"
void main(void) {
 DISPLAY_OFF;
 set_bkg_palette(0,ART_PALETTES,art_pal);
 set_bkg_palette(ART_PALETTES,ICON_PALETTES,icon_pal);
 set_bkg_data(0,ART_UNIQUE_TILES,art_tiles);
 set_bkg_data(ART_UNIQUE_TILES,ICON_UNIQUE_TILES,icon_tiles);
 VBK_REG=1;
 set_bkg_tiles(0,0,ART_WIDTH_TILES,ART_HEIGHT_TILES,art_attr);
 set_bkg_tile_xy(0,0,ART_PALETTES+icon_attr[0]);
 VBK_REG=0;
 set_bkg_tiles(0,0,ART_WIDTH_TILES,ART_HEIGHT_TILES,art_map);
 set_bkg_tile_xy(0,0,ART_UNIQUE_TILES+icon_map[0]);
 SHOW_BKG;
 DISPLAY_ON;
 while(1) vsync();
}
""")
    cli(game, "build")
    result = cli(game, "test", "game.gbc", "--frames", "160")
    screen = Image.open(game / result["screenshots"][0]).convert("RGB")
    im.paste(badge, (0, 0))
    assert screen.tobytes() == im.tobytes(), (screen.getcolors()[:10], im.getcolors())
    print("PASS: two headers, palettes, flips and all 23040 pixels")


def multibank_test(root):
    game = root / "Banked"
    game.mkdir()
    (game / "main.c").write_text("""#include <gb/gb.h>
extern const uint8_t data2[];
volatile uint8_t observed;
void main(void) {
    SWITCH_ROM_MBC5(2);
    observed = data2[0];
    while (1) vsync();
}
""")
    (game / "bank.c").write_text("""#pragma bank 2
#include <gb/gb.h>
const uint8_t data2[256] = {42};
""")
    (game / "Makefile").write_text(
        'all:\n\t"$(GBDK_HOME)/bin/lcc" -Wl-m -Wl-j -Wm-yS -Wm-yc '
        "-Wm-yt0x19 -Wm-yo4 -o game.gbc main.c bank.c\n"
    )
    (game / "plan.json").write_text(
        '[{"name":"switch","steps":[{"frames":150,"check":{"memory":{"_observed":42}}}]}]'
    )
    assert cli(game, "build")["mapper"] == "0x19"
    assert cli(game, "budget", "game.gbc")["regions"]["ROM_2"]["used"] == 256
    assert cli(game, "budget", "game.gbc", "--max", "ROM_2=1", code=1)["errors"]
    assert (
        cli(game, "qa", "game.gbc", "plan.json", "--require-assertions")["passed"] == 1
    )
    print("PASS: MBC5 bank switch, 256 bytes in ROM_2, per-bank failure gate")


def save_test(root):
    # Load a battery-backed byte, then overwrite it inside the emulator.
    (root / "save.c").write_text("""#include <gb/gb.h>
void main(void) {
    ENABLE_RAM;
    *(volatile UINT8 *)0xc800 = *(volatile UINT8 *)0xa000;
    *(volatile UINT8 *)0xa000 = 0;
    while (1) vsync();
}
""")
    lcc = Path(os.environ["GBDK_HOME"]) / "bin/lcc"
    subprocess.run(
        [lcc, "-Wm-yc", "-Wm-yt0x1B", "-Wm-ya1", "-o", "save.gbc", "save.c"],
        cwd=root,
        check=True,
    )
    fixture = root / "old.sav"
    fixture.write_bytes(b"X" * 8192)
    steps = [{"frames": 150, "check": {"memory": {"0xc800": 88}}}]
    (root / "save.json").write_text(
        json.dumps([{"name": name, "steps": steps} for name in ("first", "second")])
    )
    args = ["gbc-agent", "qa", "save.gbc", "save.json", "--save", "old.sav"]
    result = json.loads(subprocess.check_output(args, cwd=root))
    assert result["passed"] == 2 and fixture.read_bytes() == b"X" * 8192
    shutil.copyfile(root / "save.gbc", root / "ref.gbc")
    both = cli(root, *args[1:], "--compare", "ref.gbc", "--require-assertions")
    assert both["passed"] == 2 and fixture.read_bytes() == b"X" * 8192
    fixture.write_bytes(b"invalid")
    assert (
        subprocess.run(args, cwd=root, capture_output=True, check=False).returncode == 2
    )
    print("PASS: isolated MBC5 battery fixture, invalid length rejected")


def orbit_test(root):
    game = root / "orbit"
    shutil.copytree(Path(__file__).resolve().parents[1] / "examples/orbit", game)
    subprocess.run(["make", "-B"], cwd=game, check=True)
    args = ["gbc-agent", "qa", "game.gbc", "routes.json"]
    cue = json.loads(subprocess.check_output(args, cwd=game))
    assert cue["passed"] == 2
    folder = game / Path(cue["report"]).parent
    route = json.loads((folder / "report.json").read_text())["routes"][0]
    before, after = route["checkpoints"]
    assert before["rgb_sha256"] == after["rgb_sha256"]
    watches = route["watches"]
    assert [bool(w["active_frames"]) for w in watches] == [False, True, False]
    assert watches[1]["changed_frames"] >= 60
    with wave.open(str(folder / watches[1]["wav"])) as f:
        assert f.getnchannels() == 2 and f.getsampwidth() == 2
        assert f.getnframes() == watches[1]["stereo_samples"] > 0
    print("PASS: orbit, stable strip, quiet / tone / quiet WAV", watches[1])


def render_test(root):
    import hashlib

    from gbc_agent_devkit.devkit import inspect, test

    subprocess.run(
        ["gbc-agent", "init", "Drive", "--template", "render"], cwd=root, check=True
    )
    game = root / "Drive"
    rom = game / "game.gbc"
    assert not rom.exists()
    subprocess.run(["make"], cwd=game, check=True)
    meta = inspect(rom)
    assert not meta["errors"] and meta["cgb_flag"] == "0xc0"
    trace = test(
        rom, 520, game / "artifacts", "none:160,right:160,none:10,a:20,left:160,none:10"
    )
    plan = Path(__file__).resolve().parents[1] / "docs/qa-render.json"
    replay = json.loads(
        subprocess.check_output(["gbc-agent", "qa", rom, plan], cwd=game)
    )
    route = json.loads((game / replay["report"]).read_text())["routes"][0]
    assert route["watches"][1]["changed_frames"] == 2031
    assert route["watches"][2]["changed_frames"] == 0
    assert route["oam_peak"]["count"] == 8
    print(
        "PASS: motion, 2031 scrolling + 2969 stationary frames, stable stop",
        route["watches"][1]["sequence_sha256"],
    )
    assert route["watches"][3]["changed_frames"] > 0
    assert route["watches"][4]["changed_frames"] == 0
    # Count OAM use on every line and verify per-frame scroll after warm-up.
    from pyboy import PyBoy

    emulator = PyBoy(str(rom), window="null", sound_emulated=False)
    peak = lines = 0
    offsets = []
    try:
        emulator.set_emulation_speed(0)
        emulator.tick(160)
        emulator.button_press("right")
        for frame in range(180):
            emulator.tick()
            ys = [emulator.memory[0xFE00 + 4 * i] - 16 for i in range(40)]
            peak = max(peak, sum(-8 < y < 144 for y in ys))
            lines = max(
                lines, max(sum(y <= row < y + 8 for y in ys) for row in range(144))
            )
            offsets.append(emulator.screen.tilemap_position_list[100][0])
    finally:
        emulator.stop(save=False)
    steps = [(b - a) % 256 for a, b in zip(offsets[10:], offsets[11:])]
    print(
        "OAM peak, line peak, scrolling frames", peak, lines, steps.count(2), len(steps)
    )
    assert peak == 9 and lines <= 10 and all(step == 2 for step in steps)
    hashes = [
        hashlib.sha256(Image.open(f).convert("RGB").tobytes()).hexdigest()
        for f in trace["screenshots"]
    ]
    assert hashes[0] == hashes[-1], hashes
    assert hashes[:4] == [
        "6d5af0879f863bc979bff1e89afc2835ff16b2dece41b15981e7611176f42f4c",
        "3380d66b222baa79ddb153b85f3d3c873491888bfdb60513ae32a9ec2845f21c",
        "f70c160239d5479d072f59b386f8184228a2f574d6475004c4faf880a1839b5b",
        "060951251c9cda054f7cd81d2f657b1e294c4c1317fcb48829c7c9683b558420",
    ], hashes
    print("PASS: 520 frames, scroll wrap, palette, return to origin")
    header = game / "src/render.h"
    header.write_text(
        header.read_text().replace("near_scroll=(uint8_t)camera;", "near_scroll=0;")
    )
    cli(game, "build")
    bad = cli(game, "qa", "game.gbc", plan, code=1)
    watches = json.loads((game / bad["report"]).read_text())["routes"][0]["watches"]
    assert watches[1]["scroll_x"]["first_mismatch"] == {"frame": 171, "actual": 0}
    assert watches[3]["changed_frames"] > 0
    print("PASS: frozen road detected at frame 171 despite moving particles")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Disable Python optimization to run checks")
    with tempfile.TemporaryDirectory() as d:
        run(Path(d))
        multibank_test(Path(d))
        save_test(Path(d))
        orbit_test(Path(d))
        render_test(Path(d))
