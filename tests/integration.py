"""Exercise installed wheel, a real stdio session, GBDK and PyBoy in a disposable project."""

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image


async def run(root):
    def cmd(*args):
        return subprocess.check_output(args, cwd=root, text=True)

    cmd("gbc-agent", "init", "Demo")
    game = root / "Demo"
    cmd(
        "gbc-agent",
        "handoff",
        "--agent",
        "Tester",
        "--summary",
        "first marker",
        "--project",
        "Demo",
    )
    assert "first marker" in cmd("gbc-agent", "resume", "--project", "Demo")
    cmd("gbc-agent", "doctor", "--project", "Demo")
    params = StdioServerParameters(
        command=shutil.which("gbc-agent-mcp"),
        args=["--root", str(game)],
        env={"GBDK_HOME": os.environ["GBDK_HOME"]},
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
        await session.initialize()
        tools = {t.name for t in (await session.list_tools()).tools}
        print(sorted(tools))

        async def call(name, **kw):
            result = await session.call_tool(name, kw)
            assert not result.isError, result.content
            return result.structuredContent or json.loads(result.content[0].text)

        assert (await call("get_project_context"))["relay"]["status"] == "incomplete"
        cmd("git", "init", "-q", "Demo")
        cmd("git", "-C", "Demo", "config", "user.name", "Sample")
        cmd(
            "git",
            "-C",
            "Demo",
            "config",
            "user.email",
            "sample@users.noreply.github.com",
        )
        cmd("git", "-C", "Demo", "add", "HANDOFF.md")
        audit = await call("privacy_check", staged=True)
        assert (
            not audit["ok"]
            and audit["findings"][0]["rule"] == "private-file-or-artifact"
        )
        assert "HANDOFF.md" not in json.dumps(audit)
        assert not (game / ".git/hooks/gbc-privacy.py").exists()
        print("PASS: read-only MCP privacy scan")
        await call(
            "prepare_handoff",
            agent="MCP",
            summary="second marker",
            next_task="Check movement",
            acceptance="Return to x=72",
        )
        assert (
            json.loads(cmd("gbc-agent", "relay", "--project", "Demo"))["status"]
            == "ready"
        )
        cmd(
            "gbc-agent",
            "handoff",
            "--project",
            "Demo",
            "--agent",
            "CLI",
            "--summary",
            "received",
            "--next-task",
            "Test pixels",
            "--acceptance",
            "Exact match",
        )
        assert (await call("get_project_context"))["relay"]["handoff"][
            "next_task"
        ] == "Test pixels"
        assert (
            "second marker"
            in (await call("get_project_context"))["files"]["HANDOFF.md"]
        )

        async def build():
            result = await call("build_project")
            assert result["returncode"] == 0, result
            meta = await call("inspect_rom", rom="game.gbc")
            assert not meta["errors"] and meta["global_checksum_ok"], meta
            print(meta)

        await build()
        trace = await call(
            "smoke_test",
            rom="game.gbc",
            frames=222,
            inputs="none:150,right:30,none:6,left:30,none:6",
        )

        def position(path):
            im = Image.open(path)
            return min(
                x
                for x in range(160)
                for y in range(144)
                if im.getpixel((x, y)) != im.getpixel((0, 0))
            )

        a, _, b, _, c = map(position, trace["screenshots"])
        print("sprite x", a, b, c)
        assert b - a == 30 and c == a
        plan = game / "routes.json"
        shutil.copyfile(
            Path(__file__).resolve().parents[1] / "docs/qa-basic.json", plan
        )
        shutil.copyfile(game / "game.gbc", game / "dump.gbc")
        cart = await call("cart_check", rom="game.gbc", readback="dump.gbc")
        assert not cart["errors"] and cart["readback"]["sha256"] == cart["sha256"]
        for key in ("rom", "plan", "save"):
            args = {"rom": "game.gbc", "plan": "routes.json", key: "../outside"}
            rejected = await session.call_tool("run_qa", args)
            assert rejected.isError and "outside project" in str(rejected.content)
        run = await call("run_qa", rom="game.gbc", plan="routes.json")
        assert run["passed"] == run["captured"] == 1 and not run["errors"], run
        report = json.loads(Path(run["report"]).read_bytes())
        routes = json.loads(plan.read_bytes())
        digest = report["routes"][1]["checkpoints"][0]["rgb_sha256"]
        routes[1]["steps"][0]["check"]["rgb_sha256"] = digest
        routes[0]["steps"][0]["check"]["memory"]["0xfe01"] = 0
        plan.write_text(json.dumps(routes))
        bad = await asyncio.to_thread(
            subprocess.run,
            ["gbc-agent", "qa", "game.gbc", "routes.json"],
            check=False,
            cwd=game,
            capture_output=True,
        )
        assert bad.returncode == 1, bad.stderr
        rerun = json.loads(bad.stdout)
        assert (
            rerun["failed"] == rerun["passed"] == 1 and rerun["report"] != run["report"]
        )
        routes[1]["steps"][0]["check"]["rgb_sha256"] = "0" * 64
        plan.write_text(json.dumps(routes))
        assert (await call("run_qa", rom="game.gbc", plan="routes.json"))["failed"] == 2
        print("PASS: dump, MCP routes, CLI failure, RGB regression")
        # Four orientations of a test pattern with two disjoint palettes.
        im = Image.new("RGB", (160, 144))
        for y in range(144):
            for x in range(160):
                u = x % 8 if x // 8 % 2 == 0 else 7 - x % 8
                v = y % 8 if y // 8 % 2 == 0 else 7 - y % 8
                im.putpixel(
                    (x, y),
                    (80 if x < 80 else 208, 64 * (int(u < 3) + 2 * int(v < 2)), 32),
                )
        im.save(game / "test.png")
        report = await call("export_assets", png="test.png", output="art")
        print(report)
        assert report["unique_tiles"] == 1 and report["palettes"] == 2
        (game / "src/main.c").write_text("""#include <gb/gb.h>
#include <gb/cgb.h>
#include "../art/art.h"
void main(void) {
 DISPLAY_OFF;
 set_bkg_palette(0,ART_PALETTES,art_pal);
 set_bkg_data(0,ART_UNIQUE_TILES,art_tiles);
 VBK_REG=1;
 set_bkg_tiles(0,0,ART_WIDTH_TILES,ART_HEIGHT_TILES,art_attr);
 VBK_REG=0;
 set_bkg_tiles(0,0,ART_WIDTH_TILES,ART_HEIGHT_TILES,art_map);
 SHOW_BKG;
 DISPLAY_ON;
 while(1) vsync();
}
""")
        assert (await call("get_project_context"))["relay"]["status"] == "changed"
        (game / "game.gbc").unlink()
        await build()
        result = await call("smoke_test", rom="game.gbc", frames=160)
        screen = Image.open(result["screenshots"][0]).convert("RGB")
        assert screen.tobytes() == im.tobytes(), (
            screen.getcolors()[:10],
            im.getcolors(),
        )
        print("PASS: 23040 pixels")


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
    route = json.loads(Path(replay["report"]).read_text())["routes"][0]
    assert route["watches"][1]["changed_frames"] == 5000
    assert route["watches"][2]["changed_frames"] == 0
    assert route["oam_peak"]["count"] == 8
    print(
        "PASS: motion, 5000-frame scroll, stable stop",
        route["watches"][1]["sequence_sha256"],
    )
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
    print("PASS: 520 frames, scroll wrap, palette, return to origin", meta)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Disable Python optimization to run checks")
    with tempfile.TemporaryDirectory() as d:
        asyncio.run(run(Path(d)))
        save_test(Path(d))
        orbit_test(Path(d))
        render_test(Path(d))
