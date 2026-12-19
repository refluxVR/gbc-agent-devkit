# GBC Agent DevKit v0.4.1

- Bootstrap an existing game repository with optional Antigravity Web, Claude Code, Cursor, Grok and generic coding-agent entry points.
- Preview planned changes. Preserve existing game code and surface conflicting configuration before writing.
- Pin the DevKit revision and isolate dependencies outside the project. Reuse the environment on subsequent runs.
- Verify the compiler, ROM integrity, PyBoy movement, relay status and MCP SDK import on a temporary project.

## Validation

Linux x86-64, CPython 3.12, GBDK 4.6.0, PyBoy 2.9.0 and MCP SDK 1.29.0. Sixteen unit tests passed. Local setup used a temporary Git source mirror, a verified compiler archive and a local wheel cache. First install and repeated setup passed. The probe compiled a 32 KiB ROM and confirmed sprite x positions 72, 102 and 72 over 222 frames.

The integration suite separately checks the MCP protocol and three ROMs. No live Antigravity, Claude, Grok or Cursor product session, macOS, ARM or physical console has been verified. Agent detection uses hints and may require a platform flag. See the [bootstrap guide](BOOTSTRAP.md).
