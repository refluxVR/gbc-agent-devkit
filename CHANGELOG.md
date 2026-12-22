# Changelog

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
