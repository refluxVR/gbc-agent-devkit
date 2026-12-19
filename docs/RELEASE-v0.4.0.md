# GBC Agent DevKit v0.4.0

Create an instrumented CGB scene with `gbc-agent init Drive --template render`. Move with Left/Right and hold A to change the palette. The header in src/render.h implements two scroll bands, column streaming and conservative 8×8 OAM allocation. The scene layers three vehicle sprites and six trail particles. Build with make and inspect game.gbc.

Use `gbc-agent relay` to check the last handoff before editing. Both the CLI and MCP now use a common JSON record embedded in HANDOFF.md. Existing notes remain readable. New records omit automatic Git file listings. Local context requests can still return Git status and history.

## Validation

Linux x86-64, Python 3.12, GBDK 4.6.0, PyBoy 2.9.0 and MCP SDK 1.29.0. Run the two verification commands in the README.

- Ten unit tests and all six MCP calls passed. The CLI and MCP exchanged tasks in both directions and detected edits after handoff.
- Three 32 KiB ROMs compiled. Movement and 23,040 background pixels passed their previous checks.
- The new scene passed a 520-frame visual trace including four RGB frame hashes and an exact return to the starting image. A separate 180-frame rightward run peaked at 9 active sprites and 8 on one line. All 169 measured post-warmup scroll steps advanced by two pixels.

## Limits

The rendering example targets CGB only. Its camera spans 0–4080 pixels in two-pixel steps. The LYC split sits in a solid strip to absorb interrupt latency. The tile map streams IDs from a procedural column callback, not an arbitrary asset database. The allocator can reject safe overlaps because it reserves whole eight-line bands. It assumes 8×8 objects. A full CPU cycle profiler and automatic VRAM allocation are outside this release.

Golden frames use the tested emulator and compiler. Review changes before refreshing hashes. No physical device, macOS or independent agent-to-agent performance trial has been run.
