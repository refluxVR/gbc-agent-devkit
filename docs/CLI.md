# CLI reference

Install from the repository root with `pip install -e .`.

- `gbc-agent init <name> [--destination DIR]`: create a project with shared agent instructions and memory files. Refuses to overwrite a non-empty target.
- `gbc-agent doctor [--project DIR]`: report Git, Make, GBDK_HOME, PyBoy, MCP SDK and required project-file availability. It does not install dependencies.
- `gbc-agent resume [--project DIR]`: print the four canonical context files and Git state.
- `gbc-agent handoff --agent NAME --summary TEXT [--project DIR]`: append a timestamped handoff record.
- `gbc-agent checkpoint [-m MESSAGE] [--project DIR]`: stage and commit all project changes. Review `git status` first; this is intentionally explicit and does not push.

For concurrent agents, prefer isolated Git worktrees and review commits before merging.

- `gbc-agent init NAME --template empty` creates context files only. Default basic also supplies a Makefile and C source.
- `gbc-agent assets PNG --out DIR [--kind bg|obj] [--budget N] [--no-flips]` exports an 8×8 grid. See [asset guide](ASSETS.md).
- `gbc-agent-mcp --root DIR` starts the stdio server after installation with the mcp extra.

## 0.4
- `gbc-agent init Drive --template render` includes a CGB renderer and interactive scene.
- `gbc-agent handoff` also accepts --next-task, --acceptance and --validation.
- `gbc-agent relay` reads JSON task status. See [handoff protocol](AGENT-HANDOFF.md).

## 0.4.1
- `gbc-agent bootstrap [--project DIR] [--platform auto|generic|all|antigravity|grok|claude|codex|cursor] [--revision SHA] [--dry-run|--setup]` adds missing integration files. See [bootstrap guide](BOOTSTRAP.md).
- `gbc-agent verify` builds and plays a disposable probe. It requires the full development environment.
