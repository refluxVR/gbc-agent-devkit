"""Exercise GBDK PNG conversion and conservative scene accounting."""

import json
import tempfile
from pathlib import Path

from paired import run
from PIL import Image


def test(root):
    im = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(1, 16):
            im.putpixel((x, y), (248, 0 if x + y > 15 else 248, 0, 255))
    im.save(root / "actor.png")
    args = [
        "assets",
        "actor.png",
        "--kind",
        "obj",
        "--frame",
        "16",
        "16",
        "--name",
        "actor",
        "--png2asset",
        "actor",
    ]
    run(root, *args, "--budget", "1", code=2)
    assert not (root / "actor").exists()
    report = run(root, *args)
    assert report["cell_height"] == 16 and report["unique_tiles"] == 4
    run(root, *args, code=2)
    Image.new("RGB", (320, 16), (0, 0, 248)).save(root / "layer.png")
    run(root, "assets", "layer.png", "--name", "layer", "--png2asset", "layer")
    rows = [
        dict(report=f"{k}/report.json", bank=i, tile=0, palette=0)
        for i, k in enumerate(["layer", "actor"])
    ]

    def check(code=0):
        (root / "scene.json").write_text(json.dumps(rows))
        return run(root, "scene-budget", "scene.json", "--brief", code=code)

    check()
    rows[1]["bank"] = 0
    assert "overlap tiles" in check(1)["errors"][0]
    rows[1]["tile"] = 1
    assert "even" in check(1)["errors"][0]
    rows[1]["tile"] = 4
    rows.append(dict(rows[1], tile=8))
    assert "overlap palettes" in check(1)["errors"][0]
    (root / "main.c").write_text("""#include <gb/gb.h>
#include <gb/cgb.h>
#include "actor/actor.h"
#include "layer/layer.h"
void main(void){
    DISPLAY_OFF;
    set_bkg_palette(0,1,layer_palettes);
    set_bkg_data(0,layer_TILE_COUNT,layer_tiles);
    fill_bkg_rect(0,0,20,18,0);
    set_sprite_palette(0,1,actor_palettes);
    VBK_REG=1;
    set_sprite_data(0,actor_TILE_COUNT,actor_tiles);
    VBK_REG=0;
    SPRITES_8x16;
    move_metasprite_ex(actor_metasprites[0],0,S_BANK,0,88,88);
    SHOW_BKG; SHOW_SPRITES; DISPLAY_ON;
    while(1) vsync();
}
""")
    (root / "Makefile").write_text(
        'all:\n\t"$(GBDK_HOME)/bin/lcc" -Wm-yC -o game.gbc main.c actor/actor.c layer/layer.c\n'
    )
    run(root, "build")
    trace = run(root, "test", "game.gbc", "--frames", "160")
    frame = Image.open(root / trace["screenshots"][0]).convert("RGB")
    expected = Image.new("RGB", (160, 144), (0, 0, 248))
    expected.paste(im, (72, 64), im)
    assert frame.tobytes() == expected.tobytes(), (
        frame.getcolors()[:5],
        expected.getcolors(),
    )
    (root / "actor" / "actor.h").write_text("stale")
    check(2)
    print(
        "PASS: png2asset, 320px background, 8x16 metasprite in VRAM bank 1, 23040 pixels and allocation conflicts"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))
