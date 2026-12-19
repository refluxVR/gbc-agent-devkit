# GBC Agent DevKit v0.2.0

An open-source, model-agnostic workflow and starter toolkit for developing Game Boy / Game Boy Color games with AI coding agents. It is independent of ModRetro and OpenAI, and does not provide cartridge flashing or proprietary device APIs.

## What's new in v0.2.0
- Cross-agent project contract: one canonical `AGENTS.md`, with Gemini and Claude entrypoints.
- Durable project memory: `PROJECT_STATE.md` and `HANDOFF.md`.
- `gbc-agent` CLI: initialize projects, inspect local prerequisites, resume context, record handoffs, and create Git checkpoints.
- Project template with explicit validation ledger and hardware/resource budgets.
- Packaging as an installable Python CLI; optional emulator and MCP dependencies remain optional.

## Quick start
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
gbc-agent init ExampleGame --destination ~/Games
cd ~/Games/ExampleGame
# Fill in PROJECT_STATE.md and initialize Git
git init
gbc-agent doctor
gbc-agent resume
```

## Cross-agent handoff
Work in the same project directory. Before switching agents:
```bash
gbc-agent handoff --agent Codex --summary "Implemented stage select and vehicle tuning"
gbc-agent checkpoint -m "chore: checkpoint before Gemini handoff"
```
Start Gemini CLI, Claude Code, Codex, Cursor, or another agent in that directory. Ask it to read `AGENTS.md`, `SKILL.md`, `PROJECT_STATE.md`, and `HANDOFF.md` before editing. Gemini/Claude entrypoint files reference `AGENTS.md`; verify your client supports Markdown file inclusion, otherwise copy the shared instructions or configure its project rules to include that file.

`gbc-agent resume` prints the project context and Git status for easy transfer. `gbc-agent doctor` reports available tools; missing optional dependencies are reported, not installed automatically.

## Git safety
`checkpoint` stages and commits all changes in the project. Review `git status` first; do not use it if unrelated or sensitive files are present. The tool never pushes or publishes. For parallel agents, use separate Git worktrees/branches rather than concurrent edits to one working tree.

## Build and test
Install GBDK-2020 separately and set `GBDK_HOME`. The starter template and original `scripts/devkit.py` provide Makefile build, ROM inspection and optional PyBoy smoke-test functions. The smoke test is not gameplay verification. Run the kit's tests with:
```bash
python -m unittest discover -s tests -v
```

## MCP
`scripts/server.py` exposes build, ROM inspection, smoke-test, project-context and handoff tools over stdio when the optional MCP SDK is installed. Configure it per your MCP client's documentation. Build runs the project's Makefile with your local permissions: only run it on trusted projects, preferably inside a sandbox. The server's `--root` restriction is not a security sandbox.

See [docs/CLI.md](docs/CLI.md) for the command reference and [docs/AGENT-HANDOFF.md](docs/AGENT-HANDOFF.md) for the full handoff protocol.

## Reproducibility
Pin the exact GBDK release, Python version, dependency versions, build flags and emulator version in each game's `PROJECT_STATE.md`. Keep generated ROMs/screenshots in ignored output folders. Use a lockfile/container image for strict reproducibility; this starter does not yet ship a pinned compiler binary or container image.

## Scope and status
The CLI and handoff scaffolding are implemented. Actual compilation, PyBoy, MCP integration, Chromatic compatibility and physical hardware validation must be run on the target development machine. No claim of hardware validation is made by this release.

## License
MIT. Third-party tools retain their own licenses. Not affiliated with ModRetro, OpenAI, Nintendo, or any AI provider.
