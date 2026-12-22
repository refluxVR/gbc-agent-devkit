# GBC project skill
Use the GBC Agent DevKit workflow and the repository's hardware target. Prefer GBDK-2020 C for portable application code; use RGBDS/assembly selectively for measured hot paths or precise hardware effects.

## Mandatory workflow
1. Read AGENTS.md, PROJECT_STATE.md, HANDOFF.md, README.md.
2. Inspect repository status and recent history.
3. Identify target hardware (DMG, CGB, Chromatic) and mapper/RAM constraints before implementation.
4. Plan changes and define observable acceptance tests.
5. Implement in small increments; budget ROM, WRAM, VRAM, OAM, CPU time, and VBlank work.
6. Build with the pinned toolchain; inspect ROM metadata; run deterministic emulator tests.
7. Review screenshots and regressions; report untested hardware assumptions.
8. Update project state and handoff notes.

## Engineering standards
- Design for 160x144 output and real Game Boy timing/memory constraints.
- Avoid unbounded work in VBlank; keep VRAM/OAM updates within safe timing windows.
- Track sprite count/overlap, tile/map usage, palette use, bank boundaries, stack and RAM.
- Use fixed-point arithmetic or lookup tables where profiling justifies them.
- Treat raster effects, parallax, sprite multiplexing, tile streaming and sprite stacking as hardware-sensitive techniques: prototype and test on target emulators and hardware.
- Do not assume emulator success proves Chromatic compatibility. Record exact emulator/version and test scope.
- Preserve deterministic input traces for reproducible QA.

## Asset conversion
Use `gbc-agent assets input.png --kind bg --out art` for opaque tile maps or `--kind obj` for 8x8 sprites. Write each export to a new folder. Check report.json, palette and tile budgets before linking. Consume the flip flags and palette IDs in art_attr. OBJ index zero is transparent. Use a CGB path for color attributes and test any DMG fallback separately.

## Route and cartridge checks (0.5.0)
Use `gbc-agent qa game.gbc routes.json` for repeatable regressions. Start with a capture such as `[{"name":"boot","steps":[{"frames":150,"check":{}}]}]`. Review the screenshot before setting check.rgb_sha256. Give each route a fresh boot, hold keys across steps by repeating the keys list, and assert game state after transitions. Record failed, passed and capture-only routes separately. Add a step such as `{"frames":30,"watch":{"region":[0,0,160,8],"stable":true,"audio":"record"}}` to check the HUD and record stereo output on PyBoy 2.9+. Compare motion against an idle control before attributing it to a button. Use --save only with a backed-up raw SRAM fixture.
Use `gbc-agent cart-check game.gbc --readback dump.gbc` for independent offline dumps. Set --reserve-kib only for an explicit layout requirement. Keep dumps and player saves private. Test power cycles and audio separately on hardware.

## Privacy (0.6.0)
Before a commit, review staged files and run `gbc-agent privacy-check --staged`. Before a push, check each outgoing range with privacy-check --base and inspect all findings. For new branches check the entire history. Keep personal identities and private terms in local Git configuration. Never echo matched secrets. Install hooks only on request.
