---
name: gbc-development
description: Develop, compile, test and optimize real Game Boy Color ROMs using GBDK-2020 and emulator automation.
---
# GBC Development Skill
Use this skill for original GBC games, including ModRetro Chromatic targets. Never substitute an HTML recreation for a ROM. No physical flashing is performed.

## Workflow
1. Define core loop, controls, target frame rate, memory budgets, cartridge mapper and save requirements. Prefer a playable vertical slice before expanding scope.
2. Use GBDK-2020 C by default; use RGBDS for measured hot spots or a custom engine. Keep source, assets, build commands and licenses in version control. Use CGB-only mode only when intentional.
3. Design original art at native 160×144 resolution. Produce indexed tile/sprite assets, palette assignments and a tile reuse report. Use png2asset from GBDK; inspect its version-specific help before invoking.
4. Compile with `bash scripts/gbc.sh make` in the project. Run `bash scripts/gbc.sh inspect path/to/game.gbc` from the game root. Fix errors before proceeding.
5. Run `bash scripts/gbc.sh test path/to/game.gbc --frames 600 --output artifacts --inputs right:60,a:1,none:120`. Inspect screenshots and add game-specific assertions using PyBoy memory or screen data. Repeat for menus, combat, transitions, saves and long sessions. A screenshot alone is not proof of correct gameplay.
6. Profile worst-case scenes; optimize measured bottlenecks. Validate on an independent emulator such as SameBoy and request manual hardware validation when possible.
7. Deliver ROM, source, build instructions, asset credits, checksums and actual test results. Label untested features explicitly. Never claim hardware validation without it.

## Hardware and advanced design rules
- 160×144 pixels, 8×8 BG tiles, 32×32 tile maps, 40 OAM entries and at most 10 sprites per scanline. CGB has two 8 KiB VRAM banks, 32 KiB WRAM, eight BG and eight OBJ palettes of four colors each; OBJ color zero is transparent. Account for shared tiles, map attributes and sprite mode (8×8 or 8×16).
- Target approximately 59.7 Hz; budget 70,224 dots per frame, with 4,560 dots in VBlank. CPU double speed does not double PPU bandwidth. Never assume arbitrary VRAM/OAM writes are safe; use VBlank or verified access windows, DMA and bounded queues.
- Layered scrolling: use scanline scroll changes or window composition; there is no general second scrolling BG layer. HBlank effects require measured timing and graceful degradation.
- Sprite stacking, multiplexing and particles must respect per-line OAM limits. Prioritize player, threats and readable UI; cull cosmetic sprites first.
- Use fixed-point motion, lookup tables, deterministic simulation, bounded entity pools and bank-aware asset streaming. Profile before replacing C with assembly.
- Use MBC5 when larger ROMs are needed; choose ROM/RAM sizes deliberately. Avoid cross-bank pointer lifetime errors. Test bank transitions and save integrity. Do not maximize ROM size for its own sake.
- Modern feel: immediate input, clear anticipation and impact, optional hit stop, controlled screen shake, readable telegraphs, buffered actions where appropriate. Avoid excessive flicker and rapid flashing.
- Art direction: strong silhouettes, deliberate palette ramps, tile variation, readable foreground/background separation. Study commercial GBC games for techniques, not copied assets.
- Audio: prioritize feedback, manage four hardware channels, avoid music/SFX contention. Test on real speakers when available.
- QA: deterministic input traces, boundary cases, scanline stress, worst-case CPU load, reset/save tests, independent emulator comparison. Record emulator versions and distinguish static checks, smoke tests, behavioral tests and hardware tests.


## Project commands

- Run `bash scripts/gbc.sh setup` in a trusted checkout to provision the pinned toolchain. It verifies a disposable probe, separate from your game.
- Use `bash scripts/gbc.sh doctor`, `bash scripts/gbc.sh assets sheet.png --kind bg --out art` and `bash scripts/gbc.sh relay`. Read AGENTS.md, PROJECT_STATE.md and HANDOFF.md before editing. Preserve existing build conventions.
- Update PROJECT_STATE.md before `bash scripts/gbc.sh handoff --agent Builder --summary "Work done" --next-task "Task" --acceptance "Expected result" --validation "NOT RUN"`. Record only actual results. Never include credentials.
- Game design, art direction and architecture are yours to choose. Replace or bypass any engine component when useful.

## Route and cartridge checks (0.5.0)
Use `bash scripts/gbc.sh qa game.gbc routes.json` for repeatable regressions. Start with a capture such as `[{"name":"boot","steps":[{"frames":150,"check":{}}]}]`. Review the screenshot before setting check.rgb_sha256. Give each route a fresh boot, hold keys across steps by repeating the keys list, and assert game state after transitions. Record failed, passed and capture-only routes separately. Add a step such as `{"frames":30,"watch":{"region":[0,0,160,8],"stable":true,"audio":"record"}}` to check the HUD and record stereo output on PyBoy 2.9+. Compare motion against an idle control before attributing it to a button. Use --save only with a backed-up raw SRAM fixture.
Use `bash scripts/gbc.sh cart-check game.gbc --readback dump.gbc` for independent offline dumps. Set --reserve-kib only for an explicit layout requirement. Keep dumps and player saves private. Test power cycles and audio separately on hardware.

## Privacy (0.6.0)
Before a commit, review staged files and run `bash scripts/gbc.sh privacy-check --staged`. Before a push, check each outgoing range with privacy-check --base and inspect all findings. For new branches check the entire history. Keep personal identities and private terms in local Git configuration. Never echo matched secrets. Install hooks only on request.
