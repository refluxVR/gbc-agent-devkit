# Command guide

Use `gbc-agent COMMAND --help` for options. Default command results include schema_version, devkit and status. Exit 0 means the requested operation completed (PASS or CAPTURED). Exit 1 means a failed check or policy (FAIL). Exit 2 covers invalid inputs, unavailable capabilities (UNSUPPORTED) and execution errors (ERROR). Argument parser errors use stderr. Bootstrap sends setup logs to stderr.

| Command | Scope |
| --- | --- |
| `init NAME [--destination DIR] [--template basic\|render\|empty]` | Create a new folder without changing existing content |
| `doctor` | Check Git, Make, lcc and romusage. Report optional PyBoy availability |
| `verify` | Compile and play a disposable fixture, independent of your game |
| `bootstrap --project DIR` | [Optional pinned launcher](BOOTSTRAP.md) |
| `build [--project DIR] [--rom game.gbc]` | Run the default Make target with -B, validate the ROM and record fresh companion files |
| `inspect ROM` | CGB flag, logo, ROM size and checksums |
| `budget MAP_OR_ROM [--max REGION=PCT]` | Static linker usage by region |
| `test ROM [--frames 600] [--inputs none:150,right:30]` | Single-button capture under artifacts/ |
| `qa ROM PLAN [--output DIR] [--save FILE]` | [Replay, assert and collect evidence](QA.md) |
| `assets PNG --audit` or `assets PNG --out DIR` | [Check or export a static PNG](ASSETS.md) |
| `cart-check ROM [--readback FILE]` | Offline header, reserved tail and dump checks |
| `privacy-check [--staged \| --base REF] [--install-hooks]` | [Local Git checks](PRIVACY.md) |

## Build once, check matching evidence

Use a trusted Makefile. Set GBDK_HOME, and pass `-Wl-m -Wl-j -Wm-yS` to GBDK lcc at link time to emit .map, .noi and .sym. The provided templates already do this. Use `gbc-agent build --project Game --rom build/level.gbc` if the default Make target emits Game/build/level.gbc. Use relative output paths inside the project. On Make failure the CLI returns a short diagnostic and a log path relative to the build project. Treat the complete build.log as confidential.

Build writes level.build.json alongside the ROM, with the configured GBDK version code, ROM metadata and SHA-256 digests of the ROM and any fresh .sym and .map outputs. An existing companion left unchanged by Make is rejected. The fingerprints check consistency within a trusted build. They cannot establish the provenance of untrusted files or detect a deliberately incorrect Makefile. Rebuild after editing code. Keep the generated files, route evidence and saves private.

Symbol checks require a matching manifest and .sym file. A ROM budget requires its matching manifest and .map. Direct map analysis works without a manifest and reports a null ROM digest. Fixed addresses, screenshot assertions and cart checks work on standalone ROMs.

## Budget limits

```sh
gbc-agent budget game.gbc --max ROM_0=90 --max WRAM_LO=80
gbc-agent budget game.map
```

Uses GBDK romusage JSON and linker areas. Each limit is an integer percentage from 0 to 100, compared against raw bytes before rounding. Get region names from the unfiltered report. A requested but missing region is an error. Unlisted banks, stack peaks, shadow OAM, dynamically allocated memory and loaded VRAM may be unknown. Never infer unused space from a missing row or count padding bytes in a ROM to estimate capacity.

One ROM bank is 16 KiB. MBC5 images above 4 MiB trigger a warning in ROM-bound budgets. Check 9-bit switching, banked calls, bankpack and the target cartridge. ROM inspection and readback comparisons remain independent of this policy.

## Compare budgets

```sh
gbc-agent budget new/game.gbc --compare old/game.gbc --reserve-kib 64 --max ROM_0=90
gbc-agent budget new/game.gbc --compare old/game.gbc --packing new/parts.json --baseline-packing old/parts.json
```

Deltas are candidate minus baseline. Percentage limits apply to the candidate. Reserve checks apply to both ROMs. Each report lists image capacity, bytes used in reported ROM banks and the highest nonempty ROM bank. Delta values for missing regions are null. A bare map has no ROM capacity or reserve evidence. For example, relinking the same fixture at 8 and 4 MiB can leave the linked bytes unchanged. Capacity alone cannot quantify compression.

Each optional packing file must be a JSON object with the exact lowercase ROM digest in `rom_sha256` and nonnegative integer byte counts for `tiles`, `indices`, `commands`, `alignment` and `decoder_buffer`. The first four counts sum to stored_bytes. Decoder memory is separate. The project supplies these counts. The tool verifies the binding and arithmetic. Both breakdowns are required for a packing delta.

## Brief output

Append `--brief` to any command. Check the exit code and status before reading details. A failing check retains its code, errors, warnings and applicable route requirements. Paired QA includes per-channel counts and the first differing route's details. Read the referenced report for other routes, hashes and screenshots. Avoid pasting raw logs into prompts.

QA always writes evidence. Brief build, inspect, budget, test and cart-check results store their full JSON in a new folder under artifacts/ in the current directory. A storage failure returns exit 2. Privacy findings, input errors and other commands retain their fields with compact whitespace. Brief mode adds no reports to privacy checks or bootstrap dry runs. Keep artifacts/ ignored in every working directory. Names, paths, memory and screenshots can contain private information.

### Measure CLI output

In a development environment with the emulator extra, GBDK 4.6.0 and optional `tiktoken 0.14.0`, run `python tests/measure_tokens.py`. The first run may download the public o200k_base vocabulary. Token counting is local. The CLI has no tokenizer dependency.

The benchmark counts one invocation per scenario, including failures. It compares default stdout with minified JSON and the same result rendered in brief mode. Each includes the trailing newline. Generated evidence paths cause small run-to-run variations. The aggregate is the reduction in total stdout tokens for that mix of commands. It excludes stderr, prompts, model responses, follow-up file reads and billing.

## Capacity policy and MBC5 addressing

```sh
gbc-agent budget new/game.gbc --compare old/game.gbc --max-rom-kib 4096 --brief
gbc-agent cart-check new/game.gbc --max-rom-kib 4096 --brief
```

The optional positive KiB limit applies to the whole candidate file, including padding. Equality passes. A larger file fails with exit 1. A bare map lacks capacity evidence and gives exit 2 when a limit is requested. An older baseline may exceed the new target. Without a limit, ROM-bound MBC5 budgets above 4 MiB still warn. Pick a limit for the actual cartridge and toolchain.

MBC5 ROM banks are 16 KiB. Banks 0–255 fit in eight bits. Bank 256 requires the ninth bit. Going back to low banks must also clear it. A checksum, valid dump or 8 MiB link alone provides no evidence that runtime selection works. GBDK 4.6.0 documents these constraints in gb/gb.h for SWITCH_ROM_MBC5_8M.

- Keep the switching and restoration code in fixed ROM.
- Avoid mixing this macro with SWITCH_ROM or SWITCH_ROM_MBC5. CURRENT_BANK does not track full 9-bit selection. Banked SDCC calls are unsupported with this macro. The documented bankpack limit is 4 MiB.
- From a DevKit checkout run `python tests/boundary.py`. The test builds two 8 MiB fixtures, writes distinct tags into unused space in disposable copies, recomputes global checksums, and reads the switchable window at CPU address 0x7100. Both pass file checks. QA must detect the 8-bit version aliasing 256 to 0, 257 to 1 and 511 to 255. The 9-bit version must return the correct values through repeated high and low transitions.
- For your own game, use a known resource or record a marker in WRAM after reading the resource. Assert that value in QA before and after restoring a low bank. Verify on the target device independently.
