# GBC Agent DevKit v0.3.0

## PNG asset pipeline

- Convert 8×8 background tiles and sprite sheets with the new assets command or export_assets MCP tool.
- Pack RGB555 palettes, reuse exact and mirrored patterns, and enforce a tile budget before writing output.
- Export native 2bpp data, maps, attributes, palettes, a GBDK C header and a JSON budget report.
- Use the same implementation from the installed CLI and source scripts. ROM inspection now fails on a bad global checksum.

## Verification

Eight unit tests passed on Linux. A Python MCP client called all six tools. GBDK built two ROMs. PyBoy confirmed sprite movement and an exact match for a 160×144 test pattern. The repository includes a GitHub Actions workflow for these checks.

## Preview limitations

No physical hardware or macOS run yet. The exporter requires prepared pixel art and supports 8×8 cells only. It does not allocate across multiple banks, automate metasprite assembly or perform lossy palette reduction.
