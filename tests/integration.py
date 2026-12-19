"""Exercise installed wheel, a real stdio session, GBDK and PyBoy in a disposable project."""

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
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

        await call("prepare_handoff", agent="MCP", summary="second marker")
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
        (game / "game.gbc").unlink()
        await build()
        result = await call("smoke_test", rom="game.gbc", frames=160)
        screen = Image.open(result["screenshots"][0]).convert("RGB")
        assert screen.tobytes() == im.tobytes(), (
            screen.getcolors()[:10],
            im.getcolors(),
        )
        print("PASS: 23040 pixels")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Disable Python optimization to run checks")
    with tempfile.TemporaryDirectory() as d:
        asyncio.run(run(Path(d)))
