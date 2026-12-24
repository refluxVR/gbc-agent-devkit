# Changelog

## 0.7.2

- Added optional ROM size limits and a positive and negative MBC5 latch test spanning banks 255 and 256.
- Extended QA to HRAM and active WRAM pages, selected routes, separate save fixtures and explicit game update counters.
- Added targeted png2asset conversion, static scene budgets and an optional independent SameBoy LCD write probe.
- Added executable regression cases for missed updates, channel restoration, incompatible SRAM layouts and VRAM allocation conflicts.

## 0.7.1

- Added paired replay with per-ROM symbols, isolated saves, first differences and screenshots around them.
- Split ROM capacity, linked bytes and optional project-reported packing costs in budget comparisons.
- Added approved SHA-256 and release file or ZIP member checks alongside offline readback.
- Added optional brief JSON, local build diagnostics, paired regression fixtures and a token benchmark.

## 0.7.0

- Unified ROM inspection, smoke capture, Make builds, linker budgets and symbol assertions in the CLI.
- Added build manifests, fixed-WRAM .sym checks, required route names and read-only PNG audits.
- Reduced the default launcher to a generic profile with explicit revision changes and optional single-platform configuration.
- Removed the server, automatic Git commits, handoff workflows and duplicate template trees.

## 0.6.1

- Separated per-line road movement from animated particles and added strict assertion coverage.
- Kept private notes out of the initial index. Added distinct header prefixes for multiple sheets.

## 0.6.0
- Added offline Git privacy checks for CLI and MCP, with optional local pre-commit, commit-msg and pre-push hooks. See the [privacy guide](docs/PRIVACY.md).

## 0.5.0
- Added a fixed-point perspective demo, frame-by-frame motion checks, RGB sequence comparisons and stereo WAV recording.
- Added JSON route playback with simultaneous inputs, RGB and memory assertions, OAM sampling, isolated battery fixtures and per-run evidence.
- Added strict offline readback comparison and optional ROM tail checks. Both workflows are available via CLI and MCP. See [examples](docs/RELEASE-v0.5.0.md).

## 0.4.1
- Added multi-agent repository bootstrap, cloud setup, pinned dependencies and a disposable verification command. See [setup](docs/BOOTSTRAP.md).

## 0.4.0
- Added the CGB render template and visual and OAM regression tests.
- Shared structured handoffs between CLI and MCP with drift checks.
- Documented a repeatable cross-agent evaluation protocol.

## 0.3.0
- Added the PNG-to-GBDK pipeline and export_assets MCP tool.
- Unified installed and checkout commands and enforced ROM global checksums.
- Added full stdio, ROM build, sprite motion and pixel comparison checks.
- Added a Linux CI workflow and updated project ignores.

## 0.2.0 — 2026-12-19
- Added cross-agent project template with AGENTS.md, GEMINI.md and CLAUDE.md.
- Added durable PROJECT_STATE.md and HANDOFF.md.
- Added `gbc-agent` CLI commands: init, doctor, resume, handoff, checkpoint.
- Added installable Python package metadata and optional dependency groups.
- Expanded MCP server with project context and handoff tools.
- Added handoff protocol and CLI documentation.
- Added workflow tests; no GBDK build, emulator integration, MCP runtime, or physical hardware test is claimed.

## 0.2.1
- Fixed installed CLI template lookup by packaging project and basic templates as package resources.
- `gbc-agent init` now creates a runnable basic GBDK C project by default; `--template empty` creates a documentation-only project.
- Added `gbc-agent-mcp` entry point and moved MCP server into the installable Python package.
- Added explicit GBDK compiler detection to `doctor`.
- Validation in this build environment: CLI editable installation and init/resume/handoff smoke test PASS; existing unit tests 4/4 PASS; GBDK compile, PyBoy execution and MCP client integration BLOCKED because the required binaries/packages are not present and network package installation is unavailable.
