# Convert PNG art for Game Boy Color

Run from your game directory after installing the kit. The output folder must be new.

```sh
gbc-agent assets stage.png --audit --budget 192
gbc-agent assets stage.png --kind bg --out art --budget 192
gbc-agent assets hero.png --kind obj --out hero --name hero --no-flips
```

Use --audit instead of --out to check without writing files. This estimates the built-in static export layout. For 8×16 sprites, metasprites or large maps use GBDK png2asset and verify the resulting scene separately.

Use a single static PNG, 8–256 pixels per side in multiples of 8. The exporter converts RGB to RGB555 by dropping the lowest three bits of each channel. It preserves all distinct hardware colors. BG tiles require opaque pixels and at most four colors. OBJ tiles allow three opaque colors plus alpha zero. Fractional alpha fails with a pixel coordinate. The tool does not resize, dither or repaint the input.

The exporter packs larger color sets first, then minimizes new colors per palette. Eight palettes are available per export. Greedy packing can fail on a solvable layout. Simplify the palette or split the input. Coordinate palette and tile allocations across exports yourself.

| Output | Meaning |
|---|---|
| tiles.bin | Unique 8×8 tiles, 16 bytes each, low plane then high plane per row |
| map.bin | Row-major tile IDs starting at zero, one byte per input tile |
| attr.bin | Palette in bits 0–2, horizontal flip in bit 5, vertical flip in bit 6 |
| pal.bin | Four little-endian RGB555 words per palette |
| art.h | Same data as static C arrays and dimensions for GBDK |
| report.json | Input hash, dimensions, palette use, tile count, bytes saved on tile patterns |

Exact indexed patterns share storage across palettes. Mirrored patterns also share storage unless you pass `--no-flips`. The tile budget is 1–256, one bank with 8-bit IDs. Map, attribute and palette bytes are separate from the tile savings.

## Background example

Use a unique lowercase C prefix for each sheet included together. The default prefix is art. With --name hero, hero/art.h defines hero_tiles, hero_map, hero_pal, hero_attr and HERO_ constants under its own include guard. Reusing a prefix can mask a second header. Set palette and tile offsets when loading multiple sheets. For the basic template put the output in art/ alongside src/. The integration test contains a complete scene.

```c
#include <gb/gb.h>
#include <gb/cgb.h>
#include "../art/art.h"

void load_scene(void) {
    DISPLAY_OFF;
    set_bkg_palette(0, ART_PALETTES, art_pal);
    set_bkg_data(0, ART_UNIQUE_TILES, art_tiles);
    VBK_REG = 1;
    set_bkg_tiles(0, 0, ART_WIDTH_TILES, ART_HEIGHT_TILES, art_attr);
    VBK_REG = 0;
    set_bkg_tiles(0, 0, ART_WIDTH_TILES, ART_HEIGHT_TILES, art_map);
    SHOW_BKG;
    DISPLAY_ON;
}
```

In GBDK APIs with an 8-bit tile count, pass zero for 256 tiles. Use a CGB-only target for scenes requiring color attributes or supply your own monochrome fallback. OBJ exports describe 8×8 cells. Use set_sprite_palette, set_sprite_data, set_sprite_tile and set_sprite_prop, then position sprites explicitly. 8×16 pairing and metasprite layout are outside this release.
