# Validation report · 0.3.0

Local Linux x86-64 · Python 3.12.16 · Pillow 13.0.0 · GBDK 4.6.0 · PyBoy 2.9.0 · MCP Python SDK 1.29.0

## Commands

Install the wheel with the full dependencies and export GBDK_HOME. Run from the toolkit root.

```sh
python -m unittest discover -s tests -v
python tests/integration.py
```

## Results

| Check | Observation |
|---|---|
| Unit tests | 8 passed. Alpha, tile limits, budgets, mirrored patterns, OBJ encoding, ROM checks and project workflow |
| Installed CLI | Init, doctor, handoff and resume passed |
| MCP stdio | Initialization, discovery and all six tools passed with the Python client |
| Basic build | 32,768 bytes, CGB flag 0x80. Header and global checksum valid |
| Input trace | After 150 frames at rest, 30 right, 6 idle, 30 left and 6 idle. Left edge x = 72, 102, 72 at frames 150, 186 and 222 |
| Exported background | 360 cells of a deliberately repetitive fixture, 2 palettes, 1 unique pattern. All 23,040 RGB pixels matched the frame at 160 |
| Second build | 32,768 bytes. Header and global checksum valid |

The test input uses channel values divisible by eight. Arbitrary 24-bit colors lose their low three bits in RGB555. Fixture savings do not predict compression for other art. No hardware, audio, frame-time, macOS, Windows, hosted Actions or individual coding-agent client validation. The local MCP environment emitted a Pydantic settings warning during startup. All calls returned successfully.

## ROM SHA-256 on this run

- Basic `0ec5c5b14977cbc9491fbfb945c85952ea085ec6873a38ff7046a0fcaa0f850c`
- Background `fe35c00787517d6895a3d62c6edac60eed082fb4aed62977421bcefbbb28c343`
