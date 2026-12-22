# GBC Agent DevKit v0.5.0

## Replay a test plan

With the emulator extra installed, run the following from the DevKit root.

```sh
gbc-agent init Demo
make -C Demo
gbc-agent qa Demo/game.gbc docs/qa-basic.json
```

The [example](qa-basic.json) targets the basic template. It checks the first sprite's raw OAM X byte at frames 150, 186 and 222 (80 → 110 → 80). A second route captures just the initial sprite for review. Expect one pass, one capture and no failures.

For a different game, start with your own capture. This route holds Right continuously through a two-frame A press, then releases both buttons.

```json
[
  {"name":"enter scene","steps":[
    {"frames":150},
    {"frames":20,"keys":["right"]},
    {"frames":2,"keys":["right","a"]},
    {"frames":30,"check":{"region":[24,32,16,24]}}
  ]}
]
```

Each route boots independently. Supply 1–512 unique names per suite, 1–36,000 frames per step and at most one million frames total. Each step specifies all held keys. Omitting keys releases everything. Use lowercase up, down, left, right, a, b, select or start.

Each route needs a checkpoint, a watch window or a line limit. Checks sample the end of the step. A new directory under `artifacts/` (override with `--output`) contains the plan, full screenshots and report.json with ROM, plan and optional save digests and PyBoy version.

- `"check":{}` captures the full 160×144 image. Review results before approving any baseline.
- `region` selects [x, y, width, height] from the top left. To catch an outfit disappearing after a transition, choose a stable region around the character. Copy the approved report's lowercase `rgb_sha256` into the same check. It hashes raw RGB bytes in row order. Pin the emulator and timing when comparing runs.
- `"check":{"memory":{"0xc012":3}}` checks a byte in the currently mapped address space. Use addresses from the matching build. For pause or cutscene tests, check a timer before and during the freeze and again after resume.
- Set route-level `"max_line":10` to fail if a sampled line has more than ten Y matches. Every frame samples OAM and LCDC after ticking, counting 8×8 or 8×16 entries even with hidden X. The report gives the peak, its first frame and line, and frames exceeding the limit (default 10 for statistics). Mid-frame OAM changes can escape detection. This metric cannot establish frame rate or prove a visible dropout.
- For upgrade tests add `--save old.sav` and assert a known unlocked item or score. Each route gets a temporary copy of raw battery SRAM matching the header (types 0x03, 0x13, 0x1b, RAM codes 2–5). No RTC data, emulator states or writes back to the source. Run separate listening and physical power-cycle tests.

Only routes with assertions can pass. Routes with screenshots alone count as captured. CLI exit 0 means no failed checks, including capture-only runs. For a release gate also require the expected pass count and zero captures. Exit 1 signals failed assertions and exit 2 covers invalid arguments. MCP callers should check the returned counts and errors. Keep saves and reports with private player data out of source control.

## Watch motion, pauses and audio

A step can include both an end-of-step `check` and a continuous `watch`. For example, use `{"frames":18,"keys":["a"],"watch":{"region":[40,48,32,32],"first_change_by":5,"audio":"record"}}`. Regions use the same coordinates as checkpoints and default to the full screen.

- `first_change_by` sets the latest acceptable first pixel change. Frame 1 compares the first tick against the image immediately before the step. Isolate the object and compare against an idle route. An animated background can change without any input. To test reaction margin, insert a neutral step of 18 frames (about 300 ms) before a button press and check the eventual outcome against the original route.
- `max_unchanged` limits consecutive identical frames. `stable: true` instead requires no changes, useful for a HUD during camera shake. Use separate routes for separate regions. Repeated images can be intentional. Pixel changes alone cannot measure CPU load, end-to-end latency or subjective responsiveness.
- `sequence_sha256` compares the concatenated raw RGB frames within the window, excluding the pre-step baseline. Review the first run before adding a digest. [Scroll test](qa-render.json) checks 5,000 moving frames and 60 stationary frames on the render template.
- `audio` enables sound for the entire suite (PyBoy 2.9+). Each requested window saves a stereo WAV. Use `record` for listening, `active` for at least one frame with varying PCM samples or `quiet` for none. An activity check cannot distinguish an effect from background music or detect the correct pitch. Inspect the WAV and compare game-specific music state. Without audio requests, sound is disabled.
- For campaign branches use one route per result and assert the next menu and unlocked flags. For crowded combat, sample the worst overlaps and check the player's position before and after a transformation. Give intentional animation holds their own steps.

### Orbit example

From the repository root, build and run the [perspective demo](../examples/orbit/main.c).

```sh
make -C examples/orbit
gbc-agent qa examples/orbit/game.gbc examples/orbit/routes.json
```

Left and Right rotate a cube made of 20 projected points. Hold A for a tone. The renderer uses lookup tables for rotation and perspective scale. The [two routes](../examples/orbit/routes.json) check the return to the initial image after one revolution, the static top strip, sprite pressure and the quiet–tone–quiet sequence. Reference digests target GBDK 4.6.0 and PyBoy 2.9.x. This is a test fixture, not a frame-rate benchmark.

## Compare a cartridge dump

```sh
gbc-agent cart-check game.gbc
gbc-agent cart-check game.gbc --readback readback.gbc
gbc-agent cart-check large.gbc --reserve-kib 64 --fill 0xff
```

The first command checks the existing CGB header, size and checksum rules. The second also compares an independent offline file byte for byte, including trailing padding. A mismatch lists zero-based 16 KiB bank indices and the first differing byte offset. Use a dump of the intended ROM size. An oversized dump fails even if the prefix matches. No device access or flashing is needed.

The optional tail policy requires exactly the chosen fill byte throughout the final N KiB (multiple of 16, smaller than the ROM). An 8 MiB image with a 64 KiB reserve checks banks 508–511. Choose the reserve and fill from the project's linker layout. A non-fill byte identifies a layout conflict under that policy. It cannot diagnose flash firmware or prove that a bank is unreadable.

Check the JSON errors list. A clean comparison does not override a failed ROM header or tail check. Any reported error gives CLI exit 1.

## Validation

Run `python -m unittest discover -s tests -v` and `python tests/integration.py`. The suite covers synthetic high-bank differences, short and oversized dumps, button holds, sprite selection, real GBDK builds, PyBoy checkpoints, deliberate assertion failures, an isolated MBC5 battery fixture and MCP stdio. Physical cartridge behavior, other emulators and game-specific routes require independent testing.
