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
