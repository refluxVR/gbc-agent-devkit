# v0.2.1 Validation Report

Date: 2026-12-19

## Verified here

- `python -m pip install --no-deps --no-build-isolation -e .`: PASS
- `gbc-agent --version`: PASS (`0.2.1`)
- `gbc-agent init SmokeGame`: PASS; generated project includes `src/main.c`, `Makefile`, agent instructions and project state files.
- `gbc-agent resume`: PASS
- `gbc-agent handoff --agent Codex ...`: PASS; handoff record written.
- `python -m pytest -q`: PASS (4 tests)
- Python compilation of package and scripts: PASS

## Not verified in this environment

- Actual GBDK compilation to `.gbc`: BLOCKED. No GBDK installation or `lcc` binary is present (`GBDK_HOME` unset). Network access is unavailable, so the toolchain could not be installed.
- PyBoy emulator boot, deterministic input and screenshot generation: BLOCKED. PyBoy is not installed and package index access is unavailable.
- MCP stdio client/server handshake and tool invocation: BLOCKED. MCP SDK is not installed and package index access is unavailable. The server module passes Python syntax compilation only.

Do not treat blocked checks as PASS. Re-run these integration checks on a machine with GBDK-2020, PyBoy and `mcp` installed. `gbc-agent doctor` reports the local prerequisites.
