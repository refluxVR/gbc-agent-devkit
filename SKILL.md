---
name: gbc-development
description: Build and verify Game Boy Color ROMs using GBDK-2020, PyBoy and structured CLI checks.
---
# Game Boy Color development

- Inspect the existing game and its build instructions. Keep game-specific choices in the project. Use an installed gbc-agent CLI or the pinned bash scripts/gbc.sh launcher. Existing ROMs can be checked directly.
- Run doctor and verify when preparing the environment. A fresh probe tests the toolchain only. Build the actual game, inspect its ROM, then run budget against its linker map. Use the project's own limits.
- Check native 160×144 output. Budget 40 OAM entries, at most ten per scanline and two 8 KiB VRAM banks. Coordinate tile indices and palettes across sheets. Use png2asset for complex exports. Check rendered output.
- Use qa with a deterministic plan. Assert input effects against fixed WRAM symbols, OAM or isolated image regions. Deliberately break the observed behavior to validate a regression test. Use --require-assertions in CI and --require-route for necessary cases. Label screenshots as captures.
- Start with --brief. Read only the relevant part of a local report on failure. See docs/QA.md for qa --compare, docs/CLI.md for budget --compare. Check a final ZIP with cart-check --release and --member. Treat missing evidence as unknown.
- Check bank transitions, saves and worst-case scenes separately. Sampled OAM and scroll traces cannot prove CPU timing. Distinguish emulator results, independent checks and actual device tests.
- Use cart-check with an independent offline readback. Keep builds, player data, credentials, private notes and test evidence local. Use privacy-check on the staged index before committing and on outgoing history before pushing.
- On large builds, set --max-rom-kib if required and test actual high-bank reads and low-bank restoration. For fast iteration use qa --route NAME. Run all mandatory routes before release. Watch game counters for cadence. Keep SameBoy timing probes separate from QA and hardware validation.
