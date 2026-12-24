# Replay, evidence and cartridge checks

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

Only routes with assertions can pass. A successful suite with any unasserted route reports CAPTURED. Use --require-assertions to fail on any such route. Repeat --require-route NAME to require individual routes. Missing names report NOT_RUN. Errors in required coverage or failed assertions give exit 1. Missing evidence files or invalid plans give exit 2. Never commit private player data.

## Check a linked variable

Run `gbc-agent build` in a project emitting .sym and .map files. See [build requirements](CLI.md). Try [the symbol plan](qa-symbols.json) on the basic template.

```json
{"memory":{"_player_x":{"type":"u8","gt":80,"lte":120},"_score":{"type":"u16_le","gte":100}}}
```

Place memory in a step's check. Use exported names exactly as spelled in the generated .sym file. Bank 0 symbols may refer to fixed WRAM C000–CFFF or HRAM FF80–FFFE. For switchable WRAM D000–DFFF the linker must supply bank 1–7 or the check must declare it, for example `{"_page":{"bank":3,"eq":39}}`. A zero bank in a switchable .sym entry is ambiguous. A declared bank must agree with a nonzero linked bank. At read time SVBK bits 0–2 must select that bank, with zero mapping to bank 1. The checker never switches banks. Missing, ambiguous or stale symbols, conflicting pages and u16_le reads crossing RAM boundaries stop the run. Local or optimized-out variables may have no label. Numeric addresses still read the currently mapped CPU space, including hardware registers. Integer shorthand means u8 equality. Use eq, gt, gte, lt and lte for unsigned ranges.

## Observe a scrolling layer

A watch can contain `"scroll_x":{"line":105,"delta":2}`. It checks the signed horizontal scroll delta modulo 256 at that line on each emulated frame and reports the first mismatch. Start after initialization. The [road example](qa-render.json) checks 2,031 moving frames, 2,969 stationary frames and a particle region separately. This measures the sampled scroll register. No frame rate or CPU utilization is inferred.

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

## Replay two ROMs

```sh
gbc-agent qa new/game.gbc routes.json --compare old/game.gbc --require-assertions --brief
```

The positional ROM is the candidate. Both machines boot independently for each route, use the same inputs and optional SRAM seed, and resolve symbols from their own verified builds. A shifted symbol is fine. A stale symbol file is an input error. Run deterministic routes with the same PyBoy version.

- Compare the entire 160×144 RGB image and all 160 OAM bytes after every tick, including offscreen entries. Checkpoint crops only limit the corresponding digest. At each memory checkpoint, compare actual values by key even when both satisfy a range.
- A difference or a failed assertion on either side fails the route. Identical capture-only routes stay CAPTURED. Use the same assertion and required-route gates as for a single ROM. Audio windows are evaluated separately on each side. There is no waveform equality check.
- In report.json, each route contains candidate results, a baseline record and a comparison. Baseline checkpoint paths resolve under baseline/. The comparison records counts of differing frames per channel, up to eight frame indices per channel, the first differing sprite field or memory value and the first RGB bounding box as [x,y,width,height]. Frames start at 1. The same frame can count in several channels.
- Inspect the paired PNGs before, at and after each channel's first divergence where available, plus the first RGB difference image. A strict failure may be intentional when animation, timing or sprite layout changes. Review it before replacing a reference. Matching routes provide evidence only for the tested inputs and observations.

For a negative control, run `python tests/paired.py`. The injected one-pixel error passes the sparse checkpoints but appears in OAM on frames 167 and 203 and RGB on 168 and 204. The suite also checks 5,270 scroll and particle frames at two ROM capacities.

## Compare a cartridge dump

```sh
gbc-agent cart-check game.gbc
gbc-agent cart-check game.gbc --readback readback.gbc
gbc-agent cart-check large.gbc --reserve-kib 64 --fill 0xff
```

The first command checks the existing CGB header, size and checksum rules. The second also compares an independent offline file byte for byte, including trailing padding. A mismatch lists zero-based 16 KiB bank indices and the first differing byte offset. Use a dump of the intended ROM size. An oversized dump fails even if the prefix matches. No device access or flashing is needed.

The optional tail policy requires exactly the chosen fill byte throughout the final N KiB (multiple of 16, smaller than the ROM). An 8 MiB image with a 64 KiB reserve checks banks 508–511. Choose the reserve and fill from the project's linker layout. A non-fill byte identifies a layout conflict under that policy. It cannot diagnose flash firmware or prove that a bank is unreadable.

Check the JSON errors list. A clean comparison does not override a failed ROM header or tail check. Any reported error gives CLI exit 1.

## Verify the release copy

```sh
gbc-agent cart-check game.gbc --expected-sha256 "$APPROVED_SHA256" --release player.zip --member play/game.gbc --readback dump.gbc --brief
```

Obtain the approved digest independently. The digest applies to the candidate ROM. Release and readback are separate byte comparisons against that ROM. Pass a standalone release ROM without `--member`. For ZIP files select one unique, unencrypted member by exact name (maximum 8 MiB). No files are extracted. Unchecked copies appear as NOT_RUN in brief output. A copy of a file cannot establish physical cartridge behavior.

## Validation

Run `python -m unittest discover -s tests -v` and `python tests/integration.py`. The suite covers synthetic high-bank differences, short and oversized dumps, button holds, sprite selection, real GBDK builds, PyBoy checkpoints, deliberate assertion failures, an isolated MBC5 battery fixture. Physical cartridge behavior, other emulators and game-specific routes require independent testing.

## Short runs and distinct SRAM fixtures

```sh
gbc-agent qa game.gbc routes.json --route menu --route resume --require-assertions --brief
gbc-agent qa new/game.gbc routes.json --compare old/game.gbc --save new.sav --baseline-save old.sav --require-assertions --brief
```

Repeat --route to run a subset in plan order. An unknown selection is an error. A required route outside the selection stays NOT_RUN and fails the suite. The saved plan digest covers the original plan. Selected route names are also recorded. Run the full suite before release.

By default both sides use the same optional seed. For a changed save layout, provide two independently prepared raw fixtures for equivalent progress. Each is size-checked and hashed separately. Each route boots from a fresh copy. Assert actual state after loading. A successful comparison of separate fixtures does not prove automatic migration of old data. Test the exact old fixture on the new build too when backward compatibility is required.

## Game update cadence

```json
[
  {"name":"active play","steps":[
    {"frames":150},
    {"frames":120,"watch":{"cadence":{
      "symbol":"_logic_tick","type":"u16_le","vblank":"_blanks",
      "pause":"_paused","ly":"_scanline",
      "expected_interval":1,"max_missed_updates":0
    }}}
  ]}
]
```

The game supplies the named variables. See [the executable fixture](../tests/runtime.py). Only symbol is required. Increment it once per completed update. Use u8 by default or u16_le for both counters. The optional VBlank variable should advance once per observed active tick. Use fixed RAM and stable values at sample time. Natural counter wrap is supported. A reset or jump by more than one fails. Read multi-byte counters from a coherent snapshot.

Each window starts with a pre-step sample. A nonzero pause byte suppresses checking for that frame and clears the current gap. With expected_interval 2, every two consecutive unchanged active samples count as a missed update. Faster updates are allowed. A window without a complete active interval fails for lack of coverage. An optional byte holding LY sampled by the game before waiting yields max_sampled_ly. LY wraps and can miss entire frames. These values describe sampled game state, with no CPU utilization or physical latency estimate.

Each side is judged against the window thresholds. Paired reports additionally summarize candidate minus baseline counts, with per-window first misses in the full report. Use the same deterministic plan and pause policy on both builds. A counter delta within the declared tolerance is informational. For a driver state regression, assert an exported mute mask before, during and after a temporary channel reservation. A state check alone cannot certify audible output.

## Independent LCD timing probe

See [SameBoy setup and scope](TIMING.md) for the experimental second emulator. It runs separately from the ordinary QA assertions.
