# GBC Agent DevKit v0.6.0

Develop Game Boy Color games with a shared project folder, a Python CLI and an optional local MCP server. Keep source, design decisions and test evidence together when switching coding agents. MIT licensed. Independent of Nintendo, ModRetro and AI providers. No device connection or flashing.

## Connect an existing game or cloud repository

Follow the [one-time setup guide](docs/BOOTSTRAP.md) for Antigravity Web, Claude Code, Grok, Cursor or Codex. Bootstrap with `--platform all --setup` from a separate DevKit checkout. New sessions use `bash scripts/gbc.sh setup`. Toolchain verification runs in a temporary directory.

## Standalone quick start

Install Python 3.10+, Git, Make and [GBDK-2020](https://github.com/gbdk-2020/gbdk-2020/releases). Set GBDK_HOME to the folder containing bin/lcc. Run these commands from the extracted toolkit on macOS or Linux.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ".[emulator,mcp]"
export GBDK_HOME="/absolute/path/to/gbdk"
gbc-agent init ExampleGame
cd ExampleGame
gbc-agent doctor
make
python -m gbc_agent_devkit.devkit inspect game.gbc
python -m gbc_agent_devkit.devkit test game.gbc --frames 222 --inputs none:150,right:30,none:6,left:30,none:6
```

The basic ROM displays a movable sprite. Inspect the screenshots under artifacts/. A generic smoke test records frames. The integration suite also checks movement and pixels. Install with `python -m pip install .` for the CLI and PNG exporter alone. Doctor checks the full setup and returns nonzero for missing extras.

## Replay routes and verify a release

Run `gbc-agent qa game.gbc routes.json` to replay simultaneous inputs, check pixels and memory, and sample sprites per line. Start with the [basic example](docs/qa-basic.json). Each route boots independently. Use `gbc-agent cart-check game.gbc --readback dump.gbc` to compare an offline dump bank by bank. [QA and cartridge guide](docs/RELEASE-v0.5.0.md)

Try [Orbit](examples/orbit/main.c) for fixed-point perspective, held-button timing and stereo cues. Build with `make -C examples/orbit` and run `gbc-agent qa examples/orbit/game.gbc examples/orbit/routes.json` with PyBoy 2.9+.

## Rendering example

Try `gbc-agent init Drive --template render` in a new directory, then run make inside Drive. The CGB example includes parallax, streamed road columns, a layered vehicle and a palette switch. See [rendering and test limits](docs/RELEASE-v0.4.0.md).

## PNG assets

Convert a static PNG with `gbc-agent assets stage.png --kind bg --out art`. Get 2bpp patterns, a tile map, CGB attributes, RGB555 palettes, a GBDK header and a budget report. See [asset guide](docs/ASSETS.md) for limits and C code.

## Switch coding agents

Read AGENTS.md, SKILL.md, PROJECT_STATE.md and HANDOFF.md. For clients without Markdown imports, ask them to open AGENTS.md explicitly. Update the design and test ledger before recording a handoff.

```sh
gbc-agent handoff --agent Codex --summary "Tested the first scene." --next-task "Check sprite overlap" --acceptance "At most ten sprites per line"
gbc-agent relay
gbc-agent resume
```

Git is optional for history. Initialize a repository inside the game folder to track it independently. Review git status before using checkpoint, which stages and commits all changes. Check file names in handoff notes and remove sensitive information before sharing. Use separate worktrees for simultaneous edits. [CLI](docs/CLI.md) · [Handoff](docs/AGENT-HANDOFF.md)

## Before publishing

Run `gbc-agent privacy-check --staged` in the game repository. Review `gbc-agent privacy-check --base origin/main` before updating an existing main branch. Use `gbc-agent privacy-check` for the complete local HEAD history. [Private configuration and optional Git hooks](docs/PRIVACY.md) stay local to each clone.

## MCP over stdio

Configure the absolute path to gbc-agent-mcp in your virtual environment, and pass GBDK_HOME to the server process.

```json
{"mcpServers":{"gbc":{"command":"/absolute/kit/.venv/bin/gbc-agent-mcp","args":["--root","/absolute/game"],"env":{"GBDK_HOME":"/absolute/gbdk"}}}}
```

Tools include get_project_context, prepare_handoff, build_project, inspect_rom, smoke_test, export_assets, run_qa, cart_check and privacy_check. Use only trusted projects. Make executes local project commands with your permissions. The project root check does not sandbox builds.

## Verification

From the toolkit root after full installation, run both commands.

```sh
python -m unittest discover -s tests -v
python tests/integration.py
```

[v0.5.0 validation](docs/RELEASE-v0.5.0.md#validation) · [v0.6.0 privacy guide](docs/PRIVACY.md) · [Changelog](CHANGELOG.md)
